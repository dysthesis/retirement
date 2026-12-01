# VMP ingredient matching repair

## Cause

The pinned NeoForge VMP release is
`vmp-neoforge-mc1.21.1-0.2.0+beta.7-neoforge.jar`
(SHA-256 `83ae410e547de92c1ca9a1b493e740e2188d9d2179e2c130891a5ab91b436486`).

Its `general.ingredient_matching.MixinIngredient` overwrites
`Ingredient.test(ItemStack)`. It builds `matchingItems` from the vanilla
`Ingredient.values` array. It does not delegate to NeoForge's
`ICustomIngredient`.

NeoForge represents the torch recipe's coal-or-charcoal array as a
`CompoundIngredient`. The enclosing ingredient has an empty vanilla
`values` array. Its custom matcher accepts coal and charcoal, but VMP builds
an empty matching set and rejects both. The recipe remains loaded and its
displayed alternatives remain correct. Both crafting grids therefore show
no result.

## Isolation

The deployed VMP and Minecraft/NeoForge server JAR hashes were checked.
A disposable local server with **only NeoForge 21.1.265 and VMP** reproduced
the failure. No Almost Unified, Polymorph, Visual Workbench or client mod
was needed.

Removing only the ingredient-matching entry from `vmp.mixins.json` restored
coal and charcoal torches in both grids. The minimal server had 1,290
recipes. The number of recipes with an advertised choice rejected by the
wrapper but accepted by its custom matcher fell from 78 to zero.

The repository repair additionally gives the JAR a private version.
Every other ZIP payload remains byte-identical to the pinned release.
No Java classes are rebuilt or changed. All other VMP mixins remain enabled.

## General failure class

This is not a torch-specific recipe error. The optimisation assumes that
vanilla ingredient storage fully defines matching. NeoForge permits
custom matching semantics, including unions, exclusions, item components
and mod-defined predicates. A cache of vanilla item identities cannot
replace those semantics.

In the full diagnostic pack, the original mixin produced 5,104 observed
rejections of valid displayed choices across 561 recipes. This is a
measured lower bound, not a count of every unusable recipe. Custom
ingredients can display examples which their contextual matcher rejects,
and some custom matchers delegate to other broken ingredient wrappers.

The diagnostic pack used all 220 deployed mod JARs, but not every runtime
configuration file. These counts describe the local reproduction, not an
inspection of the live server's recipe objects.

After disabling the mixin, the full-pack regression checked 1,128 distinct
custom ingredients with 5,870 comparisons and found no delegation
mismatches. The classes included compound, difference, block-tag and
data-component ingredients, plus ingredients from Moonlight, Mystical
Agriculture, Cucumber and Sophisticated Storage.

## Regression criterion

For each loaded custom ingredient and each sampled stack:

`Ingredient.test(stack) == ICustomIngredient.test(stack)`

`CheckCraftingIngredients.java` checks this contract over the custom
ingredients exposed by loaded recipes. Samples include displayed choices
and the empty stack. It does **not** assume that every displayed example
must be accepted by every contextual ingredient.

The check also exercises direct torch matching and recipe-manager lookup:
coal and charcoal, both grid sizes, every vertical placement, four-torch
output, and wrong fuel, wrong handle, reversed, diagonal and extra-item
layouts. There are 16 positive and 10 negative grid cases.

The check selects NeoForge's `getCustomIngredient` method by return type.
Forgified Fabric API adds a same-name method with a different return type.

This is a bounded contract check. It does not prove every custom predicate
correct for every possible component set, or prove other VMP optimisations
compatible. It catches this broader class of platform-delegation failure
without adding recipe-specific exceptions.

## Scope

The repair belongs in the repository's effective pack. The live server
was not patched, reloaded or restarted during diagnosis. It needs an
explicit deployment and maintenance restart to use the repaired JAR.

## Repository integration

The enabled VMP pin is in `nix/patched-mods.json`. Its output SHA-256 is
`28c760c63a150a5a0f4147276ed9765c08999fd80e84ef85c08f3dcbbd796aba`.
`nix/packages/vmp-ingredients.nix` repacks the pinned release without a
Gradle build. It does not change the existing source-built candidates or
invalidate their fingerprints.

The full generated graph records the private JAR in `server-only-overrides`.
The Nix server installs that JAR; the Nix client does not. Modrinth export
places raw server-only files in `server-overrides`.

The native Packwiz installer ignores pack-level overrides for raw files.
Therefore `packwiz-source`, used at the existing Prism update URL, is a
client projection with those raw files removed and its hash chain refreshed.
Existing Prism imports do not need a new URL. Ordinary server-side metafiles
remain in that projection; the installer already understands their side.
`packwiz-source-all` exposes the full graph for server/export consumers.

Small checks, with no Minecraft or VM startup:

- `checks.x86_64-linux.patched-metadata`: replacement graph, hash chain and sides.
- `checks.x86_64-linux.client-updater`: client projection, retained payload hashes
  and four projection regression tests.
- `checks.x86_64-linux.crafting-probe`: compilation and packaging of the agent.
- `scripts/test-repack-vmp.py`: four guarded-repack regression tests.

The server derivation was evaluated from the working tree: it selects the
verified patched artifact and private filename, excludes the original JAR,
and excludes the server JAR from the client build. These checks passed.
The full VM check was not rerun after the resource complaint. The optional
`modrinth-overrides` check may compile Packwiz and was not rerun; its old
exporter negative control failed as expected, and the changed Go patch
applied exactly and passed the Go syntax parser.

Deployment stages content without restarting the existing Minecraft JVM.
An explicit maintenance restart is required to activate the repair.
