"""iPhone / iPad versions of the Mac dashboard wallpaper: JARVIS core + circuit background, no live numbers
(iOS draws its own clock). Needs Jarvis running. Usage: python mobile_wallpaper.py [core_y_phone] [core_y_ipad]"""
import os, sys
import dashboard_wallpaper as D

D.OUT = os.path.expanduser("~/Pictures/HUD-Wallpapers/mobile")
D.SCREENS = {"iphone16": (393, 852, 3), "ipadpro13": (1376, 1376, 2)}   # iPad square = works both ways round
py = int(sys.argv[1]) if len(sys.argv) > 1 else 760
iy = int(sys.argv[2]) if len(sys.argv) > 2 else 534
D.LAYOUTS.update({
    "iphone16": dict(stage=(900, 1950), pos={9: (190, py), 10: (190, py + 640)}, sizes={}, scale={9: 1.5},
                     hide=[0, 1, 2, 3, 4, 5, 6, 7, 8, 11, 12, 13, 14, 15]),
    "ipadpro13": dict(stage=(1600, 1600), pos={9: (540, iy), 10: (540, iy + 640)}, sizes={}, scale={9: 1.5},
                      hide=[0, 1, 2, 3, 4, 5, 6, 7, 8, 11, 12, 13, 14, 15]),
})
D.DATE = None
paths, stamp = D.render()
for f in os.listdir(D.OUT):
    if stamp not in f:
        os.remove(os.path.join(D.OUT, f))
for k, v in paths.items():
    print(k, v)
