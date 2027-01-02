#!/bin/sh
# Dentro do Android (adb shell): prova a peca com o Java que o app usa, em 64 e 32 bits.
cd /data/local/tmp/p || exit 1
bad=0
for j in 8-x86_64 21-x86_64 25-x86_64 8-x86 21-x86; do
  cpu=${j#*-}; h=$PWD/jre$j
  export TMPDIR=$PWD LD_LIBRARY_PATH=$h/lib:$h/lib/server:$h/lib/i386/client:$h/lib/jli:$(echo $h/lib/*/jli):$(echo $h/lib/*/server):$(echo $h/lib/amd64 $h/lib/i386 | tr ' ' ':'):$PWD/$cpu
  echo "== Java $j"
  java() { $h/bin/java "$@"; }
  [ $j = 8-x86 ] && java() { o="$1"; shift; case $1 in -agent*) o="$o $1"; shift;; esac; $PWD/x86/abre_java $h/lib/i386/client/libjvm.so $o -Xms256m -Xss1m -Xrs -XX:+UseSerialGC -XX:ReservedCodeCacheSize=128m -Djava.home=$h -Djava.class.path=$2 -- $3 $4; }
  for x in "" "-agentpath:$PWD/$cpu/libchaortic_rust.so"; do
    [ -n "$x" ] && { java -Xmx256m "$x" -cp saida Prova confere > c.txt 2>&1; tail -4 c.txt; grep -q CERTO: c.txt || bad=1; }
    java -Xmx256m $x -cp saida Prova rapido 2>&1 | tail -2
  done
done
[ $bad = 0 ] && echo ANDROID-CERTO
