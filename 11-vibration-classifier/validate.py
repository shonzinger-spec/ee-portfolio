"""Synthetic-seed noise study. Seeds 3000-3019 were not used to choose the limits."""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from vibration import make_dataset, classify_window
from vibration.engine import CLASSES
from vibration.synth import LABELS

SEEDS=range(3000,3020)
NOISE_LEVELS=(.05,.12,.20,.35,.50,.80)


def main():
    matrix=np.zeros((len(NOISE_LEVELS),len(LABELS),len(CLASSES)),dtype=int)
    for row,noise in enumerate(NOISE_LEVELS):
        for seed in SEEDS:
            for expected,signal,fs in make_dataset(seed=seed,noise_std=noise):
                matrix[row,LABELS.index(expected),CLASSES.index(classify_window(signal,fs)[0])]+=1
    print("Synthetic vibration classifier validation")
    print(f"seeds={SEEDS.start}..{SEEDS.stop-1}; 24 Hz shaft; 2 s windows; noise std in m/s^2")
    print(f"METRIC windows_total {matrix.sum()}")
    recall=matrix[:,np.arange(4),np.arange(4)]/len(SEEDS)
    for noise,values in zip(NOISE_LEVELS,recall):
        print(f"METRIC recall_noise_{noise:.2f} "+" ".join(f"{name}={v:.2f}" for name,v in zip(LABELS,values)))
    false_alarms=int(matrix[:,0,1:].sum())
    print(f"METRIC normal_windows_flagged {false_alarms}/{matrix[:,0].sum()}")
    fig,axes=plt.subplots(2,3,figsize=(12,7.5))
    for ax,noise,m in zip(axes.flat,NOISE_LEVELS,matrix):
        ax.imshow(m,cmap="Blues",vmin=0,vmax=len(SEEDS)); ax.set_title(f"noise std {noise:.2f} m/s\u00b2")
        ax.set_xticks(range(5),["normal","imbalance","race","misalign","unknown"],rotation=35,ha="right")
        ax.set_yticks(range(4),["normal","imbalance","race","misalign"])
        ax.set_xlabel("Predicted"); ax.set_ylabel("True")
        for (y,x),count in np.ndenumerate(m):
            ax.text(x,y,str(count),ha="center",va="center",color="white" if count>12 else "black")
    fig.tight_layout(); out=Path(__file__).parent/"docs"; out.mkdir(exist_ok=True)
    fig.savefig(out/"confusion_matrices.png",dpi=150); plt.close(fig)
    return int(recall[:3].min()<.95 or false_alarms>2)


if __name__=="__main__": raise SystemExit(main())
