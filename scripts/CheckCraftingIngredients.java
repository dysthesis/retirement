import com.sun.tools.attach.VirtualMachine;
import java.io.PrintWriter;
import java.lang.instrument.Instrumentation;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Executor;
import java.util.concurrent.TimeUnit;

/** Check the loaded recipes, not just their JSON, on a disposable test server. */
public final class CheckCraftingIngredients {
  private static ClassLoader loader;

  public static void main(String[] args) throws Exception {
    VirtualMachine vm = VirtualMachine.attach(args[0]);
    try {
      vm.loadAgent(args[1], args[2]);
    } finally {
      vm.detach();
      if (Files.exists(Path.of(args[2]))) {
        System.out.print(Files.readString(Path.of(args[2])));
      }
    }
  }

  public static void agentmain(String output, Instrumentation instrumentation) throws Exception {
    for (Class<?> type : instrumentation.getAllLoadedClasses()) {
      if (type.getName().equals("net.minecraft.server.MinecraftServer")) {
        loader = type.getClassLoader();
        break;
      }
    }
    if (loader == null) throw new AssertionError("No loaded Minecraft server");
    Object server =
        type("net.neoforged.neoforge.server.ServerLifecycleHooks")
            .getMethod("getCurrentServer")
            .invoke(null);
    if (server == null) throw new AssertionError("No running Minecraft server");
    try (PrintWriter out = new PrintWriter(output)) {
      CompletableFuture.runAsync(
              () -> {
                try {
                  check(server, out);
                } catch (Throwable failure) {
                  failure.printStackTrace(out);
                  throw new RuntimeException(failure);
                }
              },
              (Executor) server)
          .get(120, TimeUnit.SECONDS);
    }
  }

  private static Class<?> type(String name) throws ClassNotFoundException {
    return loader.loadClass(name);
  }

  private static Object call(
      Object receiver, String owner, String name, Class<?>[] parameters, Object... arguments)
      throws Exception {
    return type(owner).getMethod(name, parameters).invoke(receiver, arguments);
  }

  private static Object id(String name) throws Exception {
    return type("net.minecraft.resources.ResourceLocation")
        .getMethod("parse", String.class)
        .invoke(null, name);
  }

  private static Object item(String name) throws Exception {
    Object registry =
        type("net.minecraft.core.registries.BuiltInRegistries").getField("ITEM").get(null);
    return call(
        registry,
        "net.minecraft.core.Registry",
        "get",
        new Class<?>[] {type("net.minecraft.resources.ResourceLocation")},
        id(name));
  }

  private static Object stack(String name) throws Exception {
    return type("net.minecraft.world.item.ItemStack")
        .getConstructor(type("net.minecraft.world.level.ItemLike"))
        .newInstance(item(name));
  }

  private static void check(Object server, PrintWriter out) throws Exception {
    Object manager =
        call(server, "net.minecraft.server.MinecraftServer", "getRecipeManager", new Class<?>[] {});
    checkCustomIngredients(manager, out);
    checkTorches(server, manager, out);
    out.println("PASS: crafting ingredient semantics and torch grids");
  }

  private static void checkCustomIngredients(Object manager, PrintWriter out) throws Exception {
    Class<?> ingredientType = type("net.minecraft.world.item.crafting.Ingredient");
    Class<?> customType = type("net.neoforged.neoforge.common.crafting.ICustomIngredient");
    Class<?> stackType = type("net.minecraft.world.item.ItemStack");
    // Forgified Fabric API adds a same-name method with a different return type.
    Method getCustom =
        Arrays.stream(ingredientType.getMethods())
            .filter(method ->
                method.getName().equals("getCustomIngredient")
                    && method.getParameterCount() == 0
                    && method.getReturnType() == customType)
            .findFirst()
            .orElseThrow();
    Method getItems = ingredientType.getMethod("getItems");
    Method test = ingredientType.getMethod("test", stackType);
    Method customTest = customType.getMethod("test", stackType);
    Object empty = stackType.getField("EMPTY").get(null);
    Collection<?> recipes =
        (Collection<?>)
            call(
                manager,
                "net.minecraft.world.item.crafting.RecipeManager",
                "getRecipes",
                new Class<?>[] {});
    Set<Object> seen = Collections.newSetFromMap(new IdentityHashMap<>());
    int customIngredients = 0;
    int comparisons = 0;
    int mismatches = 0;
    for (Object holder : recipes) {
      Object recipe =
          call(
              holder, "net.minecraft.world.item.crafting.RecipeHolder", "value", new Class<?>[] {});
      Object recipeId =
          call(holder, "net.minecraft.world.item.crafting.RecipeHolder", "id", new Class<?>[] {});
      List<?> ingredients =
          (List<?>)
              call(
                  recipe,
                  "net.minecraft.world.item.crafting.Recipe",
                  "getIngredients",
                  new Class<?>[] {});
      for (Object ingredient : ingredients) {
        if (!seen.add(ingredient)) continue;
        Object custom = getCustom.invoke(ingredient);
        if (custom == null) continue;
        customIngredients++;
        List<Object> samples =
            new ArrayList<>(Arrays.asList((Object[]) getItems.invoke(ingredient)));
        samples.add(empty);
        for (Object sample : samples) {
          boolean actual = (boolean) test.invoke(ingredient, sample);
          boolean expected = (boolean) customTest.invoke(custom, sample);
          comparisons++;
          if (actual == expected) continue;
          mismatches++;
          if (mismatches <= 20) {
            out.println(
                "FAIL: "
                    + recipeId
                    + " "
                    + custom.getClass().getName()
                    + " input="
                    + sample
                    + " Ingredient.test="
                    + actual
                    + " custom.test="
                    + expected);
          }
        }
      }
    }
    out.println(
        "Custom ingredient audit: "
            + customIngredients
            + " unique ingredients, "
            + comparisons
            + " comparisons, "
            + mismatches
            + " mismatches");
    if (customIngredients == 0 || mismatches != 0) {
      throw new AssertionError("Custom ingredient delegation failed or was not exercised");
    }
  }

  private static void checkTorches(Object server, Object manager, PrintWriter out)
      throws Exception {
    Object world =
        call(server, "net.minecraft.server.MinecraftServer", "overworld", new Class<?>[] {});
    Object holder =
        ((Optional<?>)
                call(
                    manager,
                    "net.minecraft.world.item.crafting.RecipeManager",
                    "byKey",
                    new Class<?>[] {type("net.minecraft.resources.ResourceLocation")},
                    id("minecraft:torch")))
            .orElseThrow(() -> new AssertionError("Torch recipe is missing"));
    Object recipe =
        call(holder, "net.minecraft.world.item.crafting.RecipeHolder", "value", new Class<?>[] {});
    Object provider =
        call(world, "net.minecraft.world.level.Level", "registryAccess", new Class<?>[] {});
    Object result =
        call(
            recipe,
            "net.minecraft.world.item.crafting.Recipe",
            "getResultItem",
            new Class<?>[] {type("net.minecraft.core.HolderLookup$Provider")},
            provider);
    if (call(result, "net.minecraft.world.item.ItemStack", "getItem", new Class<?>[] {})
            != item("minecraft:torch")
        || (int) call(result, "net.minecraft.world.item.ItemStack", "getCount", new Class<?>[] {})
            != 4) {
      throw new AssertionError("Torch recipe must produce four torches");
    }
    Object empty = type("net.minecraft.world.item.ItemStack").getField("EMPTY").get(null);
    int valid = 0;
    int invalid = 0;
    for (int size : List.of(2, 3)) {
      for (String fuel : List.of("minecraft:coal", "minecraft:charcoal")) {
        for (int row = 0; row < size - 1; row++) {
          for (int column = 0; column < size; column++) {
            List<Object> grid = new ArrayList<>(Collections.nCopies(size * size, empty));
            grid.set(row * size + column, stack(fuel));
            grid.set((row + 1) * size + column, stack("minecraft:stick"));
            requireTorchMatch(manager, recipe, world, size, grid, true);
            valid++;
          }
        }
      }
      for (int variant = 0; variant < 5; variant++) {
        List<Object> grid = new ArrayList<>(Collections.nCopies(size * size, empty));
        grid.set(0, stack("minecraft:coal"));
        grid.set(size, stack("minecraft:stick"));
        switch (variant) {
          case 0 -> grid.set(0, stack("minecraft:stone"));
          case 1 -> grid.set(size, stack("minecraft:dirt"));
          case 2 -> {
            grid.set(0, stack("minecraft:stick"));
            grid.set(size, stack("minecraft:coal"));
          }
          case 3 -> {
            grid.set(size, empty);
            grid.set(size + 1, stack("minecraft:stick"));
          }
          case 4 -> grid.set(1, stack("minecraft:stone"));
          default -> throw new AssertionError("Unknown negative test");
        }
        requireTorchMatch(manager, recipe, world, size, grid, false);
        invalid++;
      }
    }
    out.println("Torch grids: " + valid + " valid and " + invalid + " invalid cases passed");
  }

  private static void requireTorchMatch(
      Object manager, Object recipe, Object world, int size, List<Object> grid, boolean expected)
      throws Exception {
    Object input =
        type("net.minecraft.world.item.crafting.CraftingInput")
            .getMethod("of", int.class, int.class, List.class)
            .invoke(null, size, size, grid);
    boolean direct =
        (boolean)
            call(
                recipe,
                "net.minecraft.world.item.crafting.Recipe",
                "matches",
                new Class<?>[] {
                  type("net.minecraft.world.item.crafting.RecipeInput"),
                  type("net.minecraft.world.level.Level")
                },
                input,
                world);
    Object crafting =
        type("net.minecraft.world.item.crafting.RecipeType").getField("CRAFTING").get(null);
    Optional<?> selected =
        (Optional<?>)
            call(
                manager,
                "net.minecraft.world.item.crafting.RecipeManager",
                "getRecipeFor",
                new Class<?>[] {
                  type("net.minecraft.world.item.crafting.RecipeType"),
                  type("net.minecraft.world.item.crafting.RecipeInput"),
                  type("net.minecraft.world.level.Level")
                },
                crafting,
                input,
                world);
    boolean managed =
        selected.isPresent()
            && call(
                    selected.get(),
                    "net.minecraft.world.item.crafting.RecipeHolder",
                    "id",
                    new Class<?>[] {})
                .toString()
                .equals("minecraft:torch");
    if (direct != expected || managed != expected) {
      throw new AssertionError(
          "Torch grid "
              + size
              + "x"
              + size
              + " "
              + grid
              + ": expected="
              + expected
              + " direct="
              + direct
              + " manager="
              + managed);
    }
  }
}
