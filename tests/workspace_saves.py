"""Fault-inject the real save callbacks with memory-only Lua files and windows."""
import json
from pathlib import Path

from lupa.lua54 import LuaRuntime


PROBE = r"""
local source, scenario, action = ...
local target = '/fixture/.wezterm_workspaces.json'
local original, replacement = 'old-bytes', 'new-bytes'
local data, logs = {}, {}
if scenario ~= 'new' then data[target] = original end
local open_handles, attempts, closes, external, errors = 0, 0, 0, 0, 0
local windows = scenario:find('windows', 1, true) ~= nil

local function handle(methods, writing)
  open_handles = open_handles + 1
  methods.close = function(self)
    assert(not self.closed)
    self.closed = true
    open_handles = open_handles - 1
    if writing and scenario == 'close-error' then error('close interrupted') end
    if (writing and scenario == 'close') or (not writing and scenario == 'read-close') then
      return nil, 'close failed'
    end
    return true
  end
  return methods
end
local function open(path, mode)
  if mode == 'r' then
    if path == target and scenario == 'read-open' then return nil, 'denied', 13 end
    if not data[path] then return nil, 'missing', 2 end
    return handle({read = function()
      if scenario == 'read' then return nil, 'read failed' end
      if scenario == 'read-error' then error('read interrupted') end
      return data[path]
    end}, false)
  end
  assert(mode == 'w' and path:sub(1, #target) == target)
  attempts = attempts + 1
  if scenario == 'open' then return nil, 'read-only' end
  data[path] = ''
  return handle({
    write = function(self, value)
      data[path] = 'partial'
      if scenario == 'write' then return nil, 'full' end
      if scenario == 'interrupted' then error('interrupted') end
      if scenario ~= 'short' then data[path] = value end
      if scenario == 'write-reported' then return nil, 'write failed' end
      if scenario == 'changed' then data[target] = 'concurrent-save' end
      return self
    end,
    flush = function()
      if scenario == 'flush' then return nil, 'flush failed' end
      if scenario == 'flush-error' then error('interrupted') end
      return true
    end,
  }, true)
end
local function rename(old, new)
  assert(data[old] and open_handles == 0)
  if scenario == 'rename' then return nil, 'rename denied' end
  if windows and data[new] then return nil, 'destination exists', 13 end
  if old == target and scenario == 'windows-backup' then return nil, 'backup failed' end
  if new == target and data[old] == replacement then
    if scenario == 'windows-publish' then return nil, 'publish failed' end
    if scenario == 'windows-publish-error' then error('publish interrupted') end
  end
  data[new], data[old] = data[old], nil
  return true
end
local function remove(path)
  assert(path ~= target)
  data[path] = nil
  return true
end

local noop = function() end
local identity = function(value) return value end
local actions = setmetatable({}, {__index = function(_, name)
  return function(value) return {kind = name, value = value} end
end})
local pane = {
  get_domain_name = function() return 'WSL:Ubuntu' end,
  get_current_working_dir = function()
    if scenario == 'snapshot' then error('pane unavailable') end
    if scenario == 'url' then return {file_path = '/fixture'} end
    return 'file:///fixture'
  end,
  send_text = function() assert(action == 'jump') end,
}
local window = {
  get_workspace = function() return 'main' end,
  tabs = function() return {{panes = function() return {pane} end}} end,
  perform_action = function(_, request)
    assert(request.kind == 'CloseCurrentWindow' and request.value.confirm == false)
    closes = closes + 1
  end,
}
local host = {
  config_builder = function() return {} end, action = actions, on = noop, font = identity,
  home_dir = '/fixture', action_callback = identity,
  target_triple = windows and 'x86_64-pc-windows-msvc' or 'x86_64-unknown-linux-gnu',
  mux = {
    get_active_workspace = function() return scenario == 'no-name' and '' or 'main' end,
    all_windows = function()
      if scenario == 'no-window' then return {} end
      if scenario == 'unmatched' then return {{get_workspace = function() return 'other' end}} end
      return {window}
    end,
  },
  json_parse = function(value)
    assert(value == original)
    if scenario == 'decode' then error('invalid JSON') end
    if scenario == 'wrong-shape' then return true end
    if scenario == 'wrong-key' then return {{tabs = {}}} end
    return {other = {tabs = {}}, main = {tabs = {}}}
  end,
  json_encode = function(layout)
    if scenario == 'encode' then error('encoding failed') end
    if scenario == 'empty-encode' then return '' end
    if scenario == 'nil-encode' then return nil end
    assert(scenario == 'new' or layout.other.tabs)
    assert(layout.main.workspace == 'main')
    local expected = scenario == 'url' and '/fixture' or 'file:///fixture'
    assert(layout.main.tabs[1].panes[1].cwd == expected)
    return replacement
  end,
  log_info = function(message) logs[#logs+1] = message end,
  log_warn = noop, log_error = function() errors = errors + 1 end,
}
local env = {
  assert = assert, error = error, type = type, pcall = pcall, pairs = pairs, ipairs = ipairs,
  tostring = tostring, tonumber = tonumber, string = string, table = table, math = math,
  require = function(name) assert(name == 'wezterm'); return host end,
  io = {open = open, popen = function() external = external + 1; error('forbidden') end},
  os = {rename = rename, remove = remove, time = function() return 123 end},
}
local config = assert(load(source, '@in-memory-save', 't', env))()
local keys = {}
for _, binding in ipairs(config.keys) do keys[binding.mods .. '/' .. binding.key] = binding.action end
if action == 'save' then
  keys['CTRL|SHIFT|ALT/S'](window, pane)
elseif action == 'detach' then
  keys['CTRL|SHIFT/D'](window, pane)
elseif action == 'jump' then
  keys['CTRL|SHIFT/Z'].value.action(window, pane, 'fixture')
else
  config.mouse_bindings[1].action.value.action(window, pane, action)
end
local success = scenario == 'ok' or scenario == 'new' or scenario == 'windows-ok' or scenario == 'url'
local close = success and (action == 'detach' or action == 'ws_detach')
local expected = success and replacement or (scenario == 'changed' and 'concurrent-save' or original)
assert(data[target] == expected, 'workspace bytes changed unexpectedly')
assert(closes == (close and 1 or 0), 'unexpected window close state')
assert(open_handles == 0 and external == 0, 'leaked handle or external access')
local needs_stage = success or windows or ({
  open = true, write = true, ['write-reported'] = true, interrupted = true, short = true,
  flush = true, ['flush-error'] = true, close = true, ['close-error'] = true,
  changed = true, rename = true,
})[scenario]
assert(attempts == (needs_stage and 1 or 0), 'unexpected staging count')
for path in pairs(data) do assert(path == target, 'staging files leaked') end
local claim = table.concat(logs):find('已记录', 1, true) ~= nil
assert(not claim or success, 'premature success log')
assert(errors == (success and 0 or 1), 'missing failure log')
if action == 'save' or action == 'detach' then assert(claim == success) end
"""


def main():
    config = Path(__file__).resolve().parents[1] / ".wezterm.lua"
    source = config.read_text(encoding="utf-8")
    scenarios = (
        "ok", "new", "windows-ok", "url", "no-name", "no-window", "unmatched", "snapshot",
        "read-open", "read", "read-error", "read-close", "decode", "wrong-shape", "wrong-key",
        "encode", "empty-encode", "nil-encode", "open", "write", "write-reported", "interrupted",
        "short", "flush", "flush-error", "close", "close-error", "changed", "rename", "windows-backup",
        "windows-publish", "windows-publish-error",
    )
    actions = ("save", "detach", "ws_save", "ws_detach", "jump")
    failures = []
    for scenario in scenarios:
        for action in actions:
            lua = LuaRuntime(register_eval=False, register_builtins=False)
            try:
                lua.execute(PROBE, source, scenario, action)
            except Exception as error:
                failures.append((scenario, action, str(error).splitlines()[0]))
    if failures:
        raise AssertionError(f"{len(failures)} failing callbacks. Sample {failures[:3]}")
    print(json.dumps({"actions": len(actions), "scenarios": len(scenarios), "checks": len(actions) * len(scenarios)}))


if __name__ == "__main__":
    main()
