"""Make results/ipc_by_width.png: IPC of every test at issue width 1-4.

Run:  python3 tests/plot_results.py
"""
import glob
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'code'))
from init import read_input       # noqa: E402
from main import run              # noqa: E402

# issue width is ordered, so one blue hue from light to dark
COLORS = ['#84b9f3', '#338ced', '#1b64be', '#0e3d7e']

names, ipc = [], {w: [] for w in (1, 2, 3, 4)}
for path in sorted(glob.glob(os.path.join(HERE, 't*.txt'))):
    names.append(os.path.basename(path)[:3])
    cfg, regs, mem, ins = read_input(path)
    for w in (1, 2, 3, 4):
        s = run(cfg, regs, mem, ins, w)
        ipc[w].append(len(s.retired) / s.total_cycles)

fig, ax = plt.subplots(figsize=(9, 3.6), dpi=200)
width = 0.2
for i, w in enumerate((1, 2, 3, 4)):
    xs = [k + (i - 1.5) * width for k in range(len(names))]
    ax.bar(xs, ipc[w], width * 0.9, color=COLORS[i], label='W=%d' % w, zorder=2)
ax.set_xticks(range(len(names)))
ax.set_xticklabels(names, fontsize=9, color='#333333')
ax.set_ylabel('IPC (instructions per cycle)', fontsize=9, color='#333333')
ax.set_title('IPC of each test case at issue width 1-4', fontsize=10, loc='left', color='#111111')
ax.grid(axis='y', color='#e5e5e5', linewidth=0.8, zorder=0)
for side in ('top', 'right', 'left'):
    ax.spines[side].set_visible(False)
ax.spines['bottom'].set_color('#bbbbbb')
ax.tick_params(axis='y', labelsize=8, colors='#555555', length=0)
ax.tick_params(axis='x', length=0)
ax.legend(frameon=False, fontsize=8, ncol=4, loc='upper right')
fig.tight_layout()
out = os.path.join(ROOT, 'results', 'ipc_by_width.png')
fig.savefig(out)
print('saved', out)
