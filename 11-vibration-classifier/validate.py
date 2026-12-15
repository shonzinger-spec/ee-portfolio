"""Held-out synthetic-seed robustness study."""
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from vibration import make_dataset, classify_window


def main():
    seeds=range(900,920)
    noise_levels=(.05,.12,.20)
    matrix=np.zeros((len(noise_levels),4,4),dtype=int)
    total=0; correct=0
    for row,noise in enumerate(noise_levels):
        for seed in seeds:
            for expected,signal,fs in make_dataset(seed=seed,noise_std=noise):
                predicted,_,_=classify_window(signal,fs)
                matrix[row][("normal","imbalance","outer_race_fault","misalignment").index(expected)][("normal","imbalance","outer_race_fault","misalignment").index(predicted)] += 1
                correct += predicted==expected; total += 1
    accuracy=correct/total
    print("Synthetic vibration classifier validation")
    print("held-out seeds=900..919; noise std acceleration=0.05,0.12,0.20 m/s^2")
    print(f"METRIC windows_total {total}")
    print(f"METRIC accuracy {accuracy:.4f}")
    for i,noise in enumerate(noise_levels):
        n=int(matrix[i].sum()); ok=int(np.trace(matrix[i]))
        print(f"METRIC accuracy_noise_{noise:.2f} {ok/n:.4f}")
    fig,axes=plt.subplots(1,3,figsize=(12,4))
    for ax,noise,m in zip(axes,noise_levels,matrix):
        ax.imshow(m,cmap="Blues"); ax.set_title(f"noise std {noise:.2f} m/s²")
        ax.set_xticks(range(4),["normal","imbalance","race","misalign"],rotation=35,ha="right")
        ax.set_yticks(range(4),["normal","imbalance","race","misalign"])
        ax.set_xlabel("Predicted"); ax.set_ylabel("True")
        for y in range(4):
            for x in range(4): ax.text(x,y,str(m[y,x]),ha="center",va="center")
    fig.tight_layout(); out=Path(__file__).parent/"docs"; out.mkdir(exist_ok=True)
    fig.savefig(out/"confusion_matrices.png",dpi=150); plt.close(fig)
    return int(accuracy < .9)


if __name__=="__main__": raise SystemExit(main())
