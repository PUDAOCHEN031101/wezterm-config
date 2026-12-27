-- Only Lua tables and functions inside this fixture are exposed to the configuration.
local source = ...
local events, checks = {}, 0
local function expect(actual, expected, label)
  assert(actual == expected, label .. ': expected ' .. tostring(expected) .. ', got ' .. tostring(actual))
  checks = checks + 1
  events[#events + 1] = label .. '=' .. tostring(actual)
end

local callbacks, actions, switches, warnings = {}, {}, {}, {}
local target = '/fixture/.wezterm_workspaces.json'
local files, versions = {}, {}
local reads, writes, closes, external = 0, 0, 0, 0
local function open(path, mode)
  assert(path:sub(1, #target) == target)
  if mode == 'r' then
    if files[path] == nil then return nil, 'missing', 2 end
    reads = reads + 1
  else
    assert(mode == 'w' and path ~= target)
    writes = writes + 1
  end
  return {
    read = function(_, pattern) assert(mode == 'r' and pattern == '*all'); return files[path] end,
    write = function(self, value) assert(mode == 'w'); files[path] = value; return self end,
    flush = function() return true end,
    close = function() closes = closes + 1; return true end,
  }
end
local function rename(source, destination)
  assert(destination == target and files[source])
  files[destination], files[source] = files[source], nil
  return true
end

local function unavailable()
  error('unsupported fixture operation')
end
local workspace = '研发 窗口'
local pane = {
  get_domain_name = function() return 'WSL:Ubuntu' end,
  get_current_working_dir = function() return 'file:///home/demo/项目' end,
  split = function(_, spec) actions[#actions + 1] = spec end,
}
local window = {
  get_workspace = function() return workspace end,
  active_workspace = function() return workspace end,
  window_id = function() return 17 end,
  perform_action = function(_, action) actions[#actions + 1] = action end,
  set_config_overrides = function(_, value) switches[#switches + 1] = value.color_scheme end,
  set_right_status = function(_, value) actions[#actions + 1] = value end,
  tabs = function() return { { panes = function() return { pane } end } } end,
}
pane.window = function() return window end
local act = setmetatable({}, { __index = function(_, kind)
  return function(value) return { kind = kind, value = value } end
end })
local identity = function(value) return value end
local wezterm = {
  action = act, action_callback = identity, home_dir = '/fixture', font = identity,
  config_builder = function() return {} end, log_info = function() end,
  log_error = function(message) warnings[#warnings + 1] = message end,
  on = function(name, callback) callbacks[name] = callback end,
  mux = {
    get_active_workspace = function() return workspace end,
    all_windows = function() return { {get_workspace = function() return 'other' end}, window } end,
  },
  battery_info = function() return {{ state_of_charge = 0.421 }} end,
  strftime = function(fmt) assert(fmt == '%H:%M'); return '08:31' end,
  json_parse = function(value)
    if value == 'bad' then error('invalid fixture') end
    local decoded = {}
    for key, layout in pairs(versions[value]) do decoded[key] = layout end
    return decoded
  end,
  json_encode = function(value)
    local token = 'version-' .. tostring(writes + 1)
    versions[token] = value
    return token
  end,
  format = function(cells)
    local parts = {}
    for _, cell in ipairs(cells) do parts[#parts+1] = cell.Text or '' end
    return table.concat(parts)
  end,
}
local env = {
  assert = assert, error = error,
  pcall = pcall, type = type, tonumber = tonumber, tostring = tostring, pairs = pairs, ipairs = ipairs,
  table = table, math = math, string = string,
  require = function(name) assert(name == 'wezterm'); return wezterm end,
  io = { open = open, popen = function() external = external + 1; unavailable() end },
  os = { time = function() return 123 end, rename = rename, remove = unavailable },
}
local config = assert(load(source, '@fixture-config', 't', env))()
local function key(name, mods)
  for _, binding in ipairs(config.keys) do
    if binding.key == name and binding.mods == (mods or 'CTRL|SHIFT') then return binding.action end
  end
  error('missing binding ' .. name)
end
expect(config.automatically_reload_config, false, 'manual reload')
expect(config.default_domain, 'WSL:Ubuntu', 'default domain')
expect(#actions, 0, 'no startup actions')
expect(reads + writes, 0, 'no startup access')

local function choose(line)
  key('F9', 'CTRL|SHIFT|ALT')(window, pane)
  local prompt = actions[#actions]
  expect(prompt.kind, 'PromptInputLine', 'chooser')
  local start = #actions
  prompt.value.action(window, pane, line)
  return #actions > start and actions[#actions].value or nil
end
expect(choose(nil), nil, 'cancel')
expect(choose(''), nil, 'empty')
for _, pair in ipairs({{'c','coding'}, {'C','coding'}, {'d','docs'}, {'D','docs'}, {'s','server'}, {'S','server'}, {'11','11'}, {'项目','项目'}}) do
  local chosen = choose(pair[1])
  expect(chosen.name, pair[2], 'workspace')
  expect(chosen.spawn, nil, 'no saved cwd')
end
key('S', 'CTRL|SHIFT|ALT')()
expect(versions[files[target]][workspace].tabs[1].panes[1].domain, 'WSL:Ubuntu', 'saved domain')
local chosen = choose('1')
expect(chosen.name, workspace, 'numeric selector')
expect(chosen.spawn.args[5], '/home/demo/项目', 'saved first directory')
versions[files[target]].other = { tabs = {} }
expect(choose('other').spawn, nil, 'empty layout')
key('S', 'CTRL|SHIFT|ALT')()
expect(#versions[files[target]].other.tabs, 0, 'other workspace preserved')
expect(writes, 2, 'one write per explicit save')
expect(#warnings, 0, 'no valid layout warnings')
files[target] = 'bad'
expect(choose('x').name, 'x', 'malformed layout fallback')
expect(#warnings > 0, true, 'malformed layout reported')
expect(writes, 2, 'malformed layout not replaced')
expect(closes, reads + writes, 'all opened handles closed')

local function split(domain, uri, shortcut, direction, expected, shell)
  pane.get_domain_name = domain == false and unavailable or function() return domain end
  pane.get_current_working_dir = uri == false and unavailable or function() return uri end
  key(shortcut)(window, pane)
  local outcome = actions[#actions]
  expect(outcome.cwd, expected, 'split cwd')
  expect(outcome.domain, 'CurrentPaneDomain', 'preserve domain')
  expect(outcome.direction, direction, 'split direction')
  expect(outcome.args and outcome.args[3], shell, 'split shell')
end
local home = config.wsl_domains[1].default_cwd
local shell = 'cd ' .. home .. ' && exec bash -l'
split('WSL:Ubuntu', 'file:///D:/example', 'l', 'Right', home, shell)
split('local', {file_path = '/home/demo/资料'}, 'Enter', 'Bottom', home, shell)
split('local', 'file:///C:/My%20Files/研究/', 'Enter', 'Bottom', 'C:/My Files/研究', nil)
split('SSH:example', 'file://host/work/项目/', 'l', 'Right', '/work/项目', nil)
split(false, false, 'l', 'Right', home, shell)
local menu = config.mouse_bindings[1].action.value
menu.action(window, pane, 'split_d')
expect(actions[#actions].direction, 'Bottom', 'mouse split')
local before = #actions
menu.action(window, pane, 'cancel')
expect(#actions, before, 'mouse cancel')

for _, path in ipairs({'/demo/PROD/app', '/demo/production/app', '/demo/staging/app', '/demo/普通'}) do
  pane.get_current_working_dir = function() return { file_path = path } end
  callbacks['update-status'](window, pane)
end
expect(table.concat(switches, ','), 'Dracula-Warn,Dracula-Staging,Dracula-ROS', 'palette changes')
expect(actions[#actions], workspace .. '  ·  42%  ·  08:31 ', 'status')
expect(external, 0, 'no external process')
local title = callbacks['format-tab-title']({active_pane=pane}, nil,nil,nil,nil,80)
expect(title[2].Text, workspace .. ':普通', 'tab title')
return checks, table.concat(events, '\n')
