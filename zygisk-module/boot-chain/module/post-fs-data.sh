#!/system/bin/sh
# Short bounded native begin only; no framework probes or waits here.
MODDIR=${0%/*}
STAGE=begin
. "$MODDIR/common.sh"
capture begin "$GUARD" begin --protocol 1 || exit 21
verified || exit 21
# SAFE is retained exactly as returned. No stable, init, or retry here.
exit 0
