# from datetime import datetime, timedelta, timezone
# from pathlib import Path

# import matplotlib.pyplot as plt
# import numpy as np
import pandas as pd
from common.render import render_hnht_sim_live_compare

df_sim = pd.read_csv(
    r"\\ptw.maschinenbau.tu-darmstadt.de\daten\austausch\HiWi + Studi\Klingelhoefer_J (TL)\pi_hnht_only\eta_hnht_only_live_20250717_2_sim\experiment_1_000-01_episode.csv",
    sep=";", decimal=",")
df_real = pd.read_csv(
    r"\\ptw.maschinenbau.tu-darmstadt.de\daten\austausch\HiWi + Studi\Klingelhoefer_J (TL)\pi_hnht_only\eta_hnht_only_live_20250717_2\experiment_1_000-01_episode.csv",
    sep=";", decimal=",")
results_path = r"eta_factory_thermal_system_operation\eta_hnht_only\results"
filename = "Plot_test"
sampling_time = 30

render_hnht_sim_live_compare(results_path=results_path, filename=filename, df_real=df_real,
                             df_sim=df_sim, sampling_time=sampling_time)
