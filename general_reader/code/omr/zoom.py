# zoom.py JOB SYSTEM XA XB [ZOOM] : crop of one system (all its staves) with page x ticks every 20 px
import sys, cv2, os
sys.path.insert(0, '/home/claude/omr'); from lib import *
job, S, xa, xb = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]); z = float(sys.argv[5]) if len(sys.argv) > 5 else 2
d, L, g = load(job); sp = L['spacing']; s = L['systems'][S - 1]; y0, y1 = sys_box(s, sp, L, g); y0 = max(0, y0)
c = cv2.cvtColor(g[y0:y1, xa:xb], cv2.COLOR_GRAY2BGR); c = cv2.resize(c, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC)
c = cv2.copyMakeBorder(c, 18, 0, 0, 0, cv2.BORDER_CONSTANT, value=(255, 255, 255))
for x in range((xa // 20 + 1) * 20, xb, 20):
    xx = int((x - xa) * z); cv2.line(c, (xx, 0), (xx, 8), (0, 0, 255), 1); cv2.putText(c, str(x), (xx + 2, 15), 0, 0.4, (0, 0, 255), 1)
os.makedirs(f'{d}/zoom', exist_ok=True); p = f'{d}/zoom/z{S}_{xa}_{xb}.png'; cv2.imwrite(p, c); print(p)
