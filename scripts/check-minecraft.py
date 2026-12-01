"""NixOS driver test: shipped building blocks, terrain, integration and save/reload.

Run through nix flake check, not directly. Packwiz changes require refreshing its
index and pack hashes with just rehash. The generation profile targets fresh
worlds: existing chunks and saved Streams watersheds cannot adopt it seamlessly.
Authenticated logins, existing-world upgrades, backups and sustained load are untested.
"""

import json
import shlex
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Protocol, cast

# The NixOS test driver injects these globals. Describe its used interface
# without replacing the real machines or startup function at runtime.
if TYPE_CHECKING:

    class TestMachine(Protocol):
        def wait_for_unit(self, unit: str) -> None: ...
        def wait_until_succeeds(self, command: str, timeout: int) -> None: ...
        def succeed(self, command: str, timeout: int = 900) -> str: ...
        def execute(self, command: str) -> tuple[int, str]: ...

    server = cast(TestMachine, None)
    client = cast(TestMachine, None)
    start_all = cast(Callable[[], None], None)


try:
    with open("@settings@") as settings_file:
        settings = json.load(settings_file)
except (OSError, json.JSONDecodeError) as error:
    raise RuntimeError("Cannot read generated Minecraft test settings") from error

unit = "minecraft-server-retirement-home.service"
log_file = settings["log"]
tmux = settings["tmux"]
kits = shlex.quote(str(Path(log_file).parents[1] / "config/serilum/starterkit/kits"))


def command(text):
    return f"{tmux} send-keys -l -- {shlex.quote(text)} && {tmux} send-keys Enter"


def expect(command_text, marker):
    server.wait_until_succeeds(
        command(command_text)
        + f" && grep -F -- {shlex.quote(marker)} {shlex.quote(log_file)}",
        timeout=600,
    )


start_all()
client.wait_for_unit("multi-user.target")
try:
    for boot in range(2):
        server.wait_for_unit(unit)
        # A separate machine exercises the firewall and the Minecraft protocol.
        client.wait_until_succeeds(settings["status"], timeout=600)
        # Exercise native custom predicates, not just recipe presence or JSON.
        pid = server.succeed(f"{settings['pgrep']} -u minecraft -x java").strip()
        assert pid.isdecimal(), f"Expected one Minecraft JVM, got {pid!r}"
        ingredient_output = shlex.quote(
            str(Path(log_file).parents[1] / f"ingredient-check-{boot}.txt")
        )
        server.succeed(
            f"{settings['ingredientProbe']} {pid} "
            f"{shlex.quote(settings['ingredientAgent'])} {ingredient_output}",
            timeout=180,
        )
        if boot == 0:
            server.succeed(f"cd {kits} && cp Default.txt Local.txt")
        else:
            server.succeed(f"cd {kits} && cmp Default.txt Local.txt")
        server.succeed(command("forceload add 0 0"))
        marker = f"retirement-check-loaded-{boot}"
        expect(f"execute if loaded 0 500 0 run say {marker}", marker)
        expect("biolith describe at 0 80 0", f": {5 if boot == 0 else 4}) ")
        if boot == 0:
            server.succeed(command("setblock 0 500 0 minecraft:diamond_block"))
        # Above vanilla's height limit: also catches Tectonic falling back to defaults.
        marker = f"retirement-check-persisted-{boot}"
        expect(
            f"execute if block 0 500 0 minecraft:diamond_block run say {marker}", marker
        )
        server.succeed(command("setblock 9 500 0 minecraft:chest"))
        server.succeed(
            command("setblock 8 500 0 minecraft:crafter[orientation=east_up]")
        )
        server.succeed(
            command(
                "item replace block 8 500 0 container.0 with createdeco:red_placard"
            )
        )
        server.succeed(
            command("item replace block 8 500 0 container.1 with minecraft:white_dye")
        )
        server.succeed(command("setblock 8 499 0 minecraft:redstone_block"))
        marker = f"retirement-check-recolor-placard-{boot}"
        expect(
            f"execute if items block 9 500 0 container.* create:placard run say {marker}",
            marker,
        )
        server.succeed(command("fill 8 499 0 9 500 0 minecraft:air"))
        for x, block in [
            (2, "rechiseled:stone_tiles"),
            (6, "mcwbridges:oak_log_bridge_middle"),
            (7, "mcwroofs:oak_roof"),
        ]:
            if boot == 0:
                server.succeed(command(f"setblock {x} 500 0 {block}"))
            marker = f"retirement-check-building-{x}-{boot}"
            expect(f"execute if block {x} 500 0 {block} run say {marker}", marker)
        server.succeed(command("setblock 1 500 0 minecraft:chest"))
        for item, tag, accepted in [
            ("moredelight:toast", "supplementaries:jar_cookies", True),
            ("minecraft:cookie", "supplementaries:jar_cookies", True),
            ("minecraft:stone", "supplementaries:jar_cookies", False),
            ("sophisticatedbackpacks:backpack", "curios:back", True),
        ]:
            server.succeed(
                command(f"item replace block 1 500 0 container.0 with {item}")
            )
            marker = f"retirement-check-item-tag-{item.split(':')[1]}-{boot}"
            condition = "if" if accepted else "unless"
            expect(
                f"execute {condition} items block 1 500 0 container.0 "
                f"#{tag} run say {marker}",
                marker,
            )
        for name, enchantment, drop in [
            ("plain", "", "minecraft:diamond"),
            (
                "silk",
                '[enchantments={levels:{"minecraft:silk_touch":1}}]',
                "minecraft:diamond_ore",
            ),
            (
                "fortune",
                '[enchantments={levels:{"minecraft:fortune":3}}]',
                "minecraft:diamond",
            ),
        ]:
            server.succeed(command("data merge block 1 500 0 {Items:[]}"))
            server.succeed(command("setblock 4 500 0 minecraft:diamond_ore"))
            server.succeed(
                command(
                    f"loot insert 1 500 0 mine 4 500 0 minecraft:diamond_pickaxe{enchantment}"
                )
            )
            marker = f"retirement-check-ore-{name}-{boot}"
            expect(
                f"execute if items block 1 500 0 container.* {drop} run say {marker}",
                marker,
            )
            other = "minecraft:diamond" if name == "silk" else "minecraft:diamond_ore"
            marker = f"retirement-check-ore-exclusive-{name}-{boot}"
            expect(
                f"execute unless items block 1 500 0 container.* {other} run say {marker}",
                marker,
            )
        server.succeed(command("setblock 4 500 0 minecraft:air"))
        server.succeed(command("setblock 3 499 0 minecraft:farmland"))
        for age, half, tool_item, harvests in [
            (7, "lower", "farmersdelight:iron_knife", True),
            (6, "lower", "farmersdelight:iron_knife", False),
            (7, "lower", "minecraft:stick", False),
            (7, "upper", "farmersdelight:iron_knife", False),
        ]:
            server.succeed(command("setblock 3 501 0 minecraft:air"))
            server.succeed(command("setblock 3 500 0 minecraft:air"))
            server.succeed(command("data merge block 1 500 0 {Items:[]}"))
            server.succeed(
                command(f"setblock 3 500 0 supplementaries:flax[age={age},half=lower]")
            )
            if age == 7:
                server.succeed(
                    command("setblock 3 501 0 supplementaries:flax[age=7,half=upper]")
                )
            y = 501 if half == "upper" else 500
            key = f"{age}-{half}-{tool_item.split(':')[1]}-{boot}"
            marker = f"retirement-check-flax-state-{key}"
            expect(
                f"execute if block 3 {y} 0 supplementaries:flax[age={age},half={half}] "
                f"run say {marker}",
                marker,
            )
            server.succeed(command(f"loot insert 1 500 0 mine 3 {y} 0 {tool_item}"))
            marker = f"retirement-check-flax-drop-{key}"
            condition = "if" if harvests else "unless"
            expect(
                f"execute {condition} items block 1 500 0 container.* "
                f"farmersdelight:straw run say {marker}",
                marker,
            )
            if harvests:
                marker = f"retirement-check-flax-single-{key}"
                expect(
                    "execute if data block 1 500 0 "
                    '{Items:[{id:"farmersdelight:straw",count:1}]} '
                    f"run say {marker}",
                    marker,
                )
        server.succeed(command("setblock 3 501 0 minecraft:air"))
        server.succeed(command("setblock 3 500 0 minecraft:air"))
        server.succeed(command("setblock 1 500 0 minecraft:air"))
        for biome, accepted in [
            ("terralith:lavender_forest", True),
            ("terralith:siberian_taiga", True),
            ("minecraft:old_growth_pine_taiga", True),
            ("minecraft:plains", True),
            ("minecraft:desert", False),
        ]:
            # Biome lookup samples neighboring cells, not just the filled cell.
            server.succeed(command(f"fillbiome 4 496 4 12 504 12 {biome}"))
            marker = f"retirement-check-squirrel-{biome.split(':')[1]}-{boot}"
            condition = "if" if accepted else "unless"
            expect(
                f"execute if biome 8 500 8 {biome} {condition} biome 8 500 8 "
                f"#wildernature:spawns_squirrel run say {marker}",
                marker,
            )
        for dimension, biome, x, z in [
            ("minecraft:the_end", "nullscape:crystal_peaks", 0, 0),
            ("twilightforest:twilight_forest", "twilightforest:forest", 0, 0),
            ("minecraft:overworld", "terralith:alpine_highlands", 0, 0),
            # Larger climate regions put this seed's tropical islands beyond /locate's spawn radius.
            ("minecraft:overworld", "fishofthieves:tropical_island", -23936, -18048),
        ]:
            key = f"{biome.split(':')[1]}_{boot}"
            server.succeed(
                command(
                    f"execute in {dimension} positioned {x} 80 {z} store success storage retirement:check "
                    f"{key} byte 1 run locate biome {biome}"
                )
            )
            marker = f"retirement-check-{key}"
            expect(
                f"execute if data storage retirement:check {{{key}:1b}} run say {marker}",
                marker,
            )
        assert (
            server.succeed(f"systemctl show {unit} -p NRestarts --value").strip() == "0"
        )
        server.succeed(f"systemctl stop {unit}", timeout=120)
        assert (
            server.succeed(f"systemctl show {unit} -p Result --value").strip()
            == "success"
        )
        assert (
            server.succeed(f"systemctl show {unit} -p ExecMainStatus --value").strip()
            == "0"
        )
        if boot == 0:
            # Simulate a previous installation's generated Biolith scale.
            config = Path(log_file).parents[1] / "defaultconfigs/biolith/general.json"
            server.succeed(
                f"""echo '{{"overworld_replacement_scale":4}}' > {shlex.quote(str(config))}"""
            )
            server.succeed(f"systemctl start {unit}")
finally:
    print(server.execute(f"journalctl -u {unit} --no-pager")[1])
    print(server.execute(f"cat {shlex.quote(log_file)}")[1])
