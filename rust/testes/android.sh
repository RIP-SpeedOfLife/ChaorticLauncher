#!/bin/sh
# Dentro do Android (adb shell): prova a peca com o Java que o app usa, em 64 e 32 bits.
cd /data/local/tmp/p || exit 1
bad=0
for j in 8-x86_64 21-x86_64 25-x86_64 8-x86 21-x86; do
  cpu=${j#*-}; h=$PWD/jre$j
  export TMPDIR=$PWD LD_LIBRARY_PATH=$h/lib:$h/lib/server:$h/lib/jli:$(echo $h/lib/*/jli):$(echo $h/lib/*/server):$(echo $h/lib/amd64 $h/lib/i386 | tr ' ' ':'):$PWD/$cpu
  echo "== Java $j"
  for x in "" "-agentpath:$PWD/$cpu/libchaortic_rust.so"; do
    [ -n "$x" ] && { $h/bin/java -Xmx256m "$x" -cp saida Prova confere > c.txt 2>&1; tail -4 c.txt; grep -q CERTO: c.txt || bad=1; }
    $h/bin/java -Xmx256m $x -cp saida Prova rapido 2>&1 | tail -2
  done
done
[ $bad = 0 ] && echo ANDROID-CERTO
