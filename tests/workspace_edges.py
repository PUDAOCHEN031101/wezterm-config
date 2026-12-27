"""Independent saved-state, Unicode and cancellation checks with no OS or WezTerm APIs."""
from hashlib import sha256
import json
from pathlib import Path
from lupa.lua54 import LuaRuntime


PROBE = r"""
local source = ...
local state = { ['作业'] = {tabs = {{panes = {{cwd = 'file:///old'}}}}} }
local changes, actions, reads = {}, {}, 0
local used, closed, writes = 0, 0, 0
local handle = {
  read = function() reads = reads + 1; return state end,
  write = function(_, updated) writes = writes + 1; state = updated end,
  close = function() closed = closed + 1; return true end,
}
local function open(name, mode)
  assert(name == 'memory://workspace/.wezterm_workspaces.json')
  assert(mode == 'r' or mode == 'w')
  used = used + 1
  return handle
end
local noop = function() end
local identity = function(value) return value end
local fail = function() error('fixture unavailable') end
local act = setmetatable({}, {__index = function() return identity end})
local callbacks = {}
local host = {
  action = act, action_callback = identity, font = identity, home_dir = 'memory://workspace',
  on = function(key, f) callbacks[key] = f end,
  json_parse = identity, json_encode = identity,
  mux = { get_active_workspace = function() return '孤立' end, all_windows = function() return {} end },
  strftime = function() return '03:04' end,
  log_info = noop, log_error = noop, battery_info = fail,
  format = function(cells)
    local result = ''
    for _, cell in ipairs(cells) do result = result .. (cell.Text or '') end
    return result
  end,
}
local env = {
  assert = assert, error = error,
  type = type, tonumber = tonumber, tostring = tostring, pairs = pairs, ipairs = ipairs, pcall = pcall,
  table = table, math = math, string = string, io = {open = open},
  require = function(name) assert(name == 'wezterm'); return host end,
}
local config = assert(load(source, '@offline-edge', 't', env))()
local keys = {}
for _, binding in ipairs(config.keys) do keys[binding.mods .. '/' .. binding.key] = binding.action end
local win = {
  perform_action = function(_, action) actions[#actions + 1] = action end,
  window_id = fail, active_workspace = fail,
  set_config_overrides = function(_, options) changes[#changes+1] = options.color_scheme end,
  set_right_status = function(_, text) changes[#changes+1] = text end,
}
local pane = { get_current_working_dir = fail, get_domain_name = fail }
local function chooser()
  keys['CTRL|SHIFT|ALT/F9'](win, pane)
  return actions[#actions]
end
local prompt = chooser()
assert(prompt.description:find('1. 作业', 1, true))
assert(prompt.description:find('  c. coding\n  d. docs\n  s. server\n', 1, true))
assert(used == closed and reads == 1 and writes == 0)
state['作业'].tabs[1].panes[1].cwd = 'file:///新版/带%20空格'
prompt.action(win,pane,'1')
assert(actions[#actions].spawn.args[5] == '/新版/带%20空格')
assert(reads == 2 and writes == 0)
local trace = {prompt.description, actions[#actions].spawn.args[5]}
for _, input in ipairs({'0', '2', '中文 workspace', 'café', ' C '}) do
  chooser().action(win, pane, input)
  local choice = actions[#actions]
  assert(choice.name == input and choice.spawn == nil)
  trace[#trace+1] = choice.name
end
local count = #actions
keys['CTRL|SHIFT/F9'].action(win, pane, nil)
config.mouse_bindings[1].action.action(win, pane, nil)
assert(#actions == count and writes == 0)
callbacks['update-status'](win,pane)
assert(changes[1] == 'Dracula-ROS' and changes[2] == 'default  ·  03:04 ')
assert(keys['CTRL|SHIFT|ALT/S']() == false)
assert(writes == 0 and used == closed)
assert(state['作业'] and state['孤立'] == nil)
trace[#trace+1] = changes[2]
trace[#trace+1] = tostring(reads)
return table.concat(trace, '\n')
"""


if __name__ == "__main__":
    config = Path(__file__).resolve().parents[1] / ".wezterm.lua"
    runtime = LuaRuntime(register_eval=False, register_builtins=False)
    result = runtime.execute(PROBE, config.read_text(encoding="utf-8"))
    print(json.dumps({"trace": sha256(result.encode()).hexdigest()}))
