{
  runCommand,
  python3,
  sources,
  client,
  server,
}:
runCommand "retirement-modpacks-check" {nativeBuildInputs = [python3];} ''
  cp ${../../scripts/rehash.py} rehash.py
  cp ${../../scripts/test-rehash.py} test-rehash.py
  python3 -B test-rehash.py
  cp ${../../scripts/repack-vmp.py} repack-vmp.py
  cp ${../../scripts/test-repack-vmp.py} test-repack-vmp.py
  python3 -B test-repack-vmp.py
  cp ${../../scripts/repack-weatherglass.py} repack-weatherglass.py
  cp ${../../scripts/test-repack-weatherglass.py} test-repack-weatherglass.py
  python3 -B test-repack-weatherglass.py
  cp ${../../scripts/repack-vanillabackport.py} repack-vanillabackport.py
  cp ${../../scripts/test-repack-vanillabackport.py} test-repack-vanillabackport.py
  python3 -B test-repack-vanillabackport.py
  cp ${../../scripts/repack-jei.py} repack-jei.py
  cp ${../../scripts/test-repack-jei.py} test-repack-jei.py
  python3 -B test-repack-jei.py
  cp ${../../scripts/repack-sable.py} repack-sable.py
  cp ${../../scripts/test-repack-sable.py} test-repack-sable.py
  python3 -B test-repack-sable.py

  python3 ${./check-modpacks.py} ${sources.src} ${client} ${server}
  touch "$out"
''
