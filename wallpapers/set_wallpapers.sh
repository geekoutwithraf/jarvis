#!/bin/bash
# Apply wallpapers to all three displays.
#   ./set_wallpapers.sh [arc-cyan|mark-gold|stealth-red]          spanning HUD set (default: arc-cyan)
#   ./set_wallpapers.sh --files ULTRAWIDE PORTRAIT MACBOOK         any three images
if [ "$1" = "--files" ]; then U="$2"; P="$3"; M="$4"
else DIR="$(cd "$(dirname "$0")" && pwd)/span"; T="${1:-arc-cyan}"
  U="$DIR/span_${T}_ultrawide.png"; P="$DIR/span_${T}_portrait.png"; M="$DIR/span_${T}_macbook.png"; fi
osascript -l JavaScript - "$U" "$P" "$M" <<'JS'
ObjC.import("AppKit");
function run(argv) {
  var file = {"C49HG9x": argv[0], "HP P27h G4": argv[1], "Built-in Retina Display": argv[2]};
  var ws = $.NSWorkspace.sharedWorkspace, s = $.NSScreen.screens, out = [];
  for (var i = 0; i < s.count; i++) {
    var sc = s.objectAtIndex(i), n = sc.localizedName.js;
    if (!file[n]) { out.push(n + " -> skipped (unknown display)"); continue; }
    var opts = $.NSDictionary.dictionaryWithObjectForKey($.NSNumber.numberWithInt(3), $.NSWorkspaceDesktopImageScalingKey);
    out.push(n + " -> " + ws.setDesktopImageURLForScreenOptionsError($.NSURL.fileURLWithPath(file[n]), sc, opts, Ref()));
  }
  return out.join("\n");
}
JS
