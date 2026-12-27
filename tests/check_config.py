"""Run the repository config with a fake Lua host. Never launch or reconfigure WezTerm."""
from hashlib import sha256
import json
from pathlib import Path
from lupa.lua54 import LuaRuntime


def main():
    tests = Path(__file__).resolve().parent
    lua = LuaRuntime(register_eval=False, register_builtins=False, unpack_returned_tuples=True)
    code = (tests.parent / ".wezterm.lua").read_text(encoding="utf-8")
    checks = (tests / "config_contract.lua").read_text(encoding="utf-8")
    count, events = lua.execute(checks, code)
    print(json.dumps({"checks": count, "events": sha256(events.encode()).hexdigest()}))


if __name__ == "__main__":
    main()
