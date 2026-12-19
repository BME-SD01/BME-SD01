# ecg_engine.py
# Ethan Rudman (e.rudman2005@gmail.com - rudmane)
# Last Updated: 12/18/2026
# Core ECG waveform generator, PK/PD drug clearance, and simple FSM

"""Core ECG waveform generator, 4-drug PK/PD engine, and 20-substate clinical FSM."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

# Acute skills-lab dwell durations (seconds) per substate before advancing.
# Edit these values to compress or slow down clinical transitions.
STAGE_DWELL_S: dict[str, float] = {
    "MILD_TACHY": 6.0,
    "MOD_TACHY": 7.0,
    "SEVERE_TACHY": 7.0,
    "MILD_BRADY": 6.0,
    "SEVERE_BRADY": 7.0,
    "EXTREME_BRADY": 7.0,
    "NSR_ISOLATED_PVC": 6.0,
    "FREQUENT_PVC": 6.0,
    "VENTRICULAR_COUPLETS": 6.0,
    "VT_RUNS": 6.0,
    "SUSTAINED_VT": 6.0,
    "VT_DETERIORATING": 5.0,
    "COARSE_VF": 12.0,
    "MEDIUM_VF": 12.0,
    "FINE_VF": 15.0,
    "AGONAL_ESCAPE": 8.0,
    "ADENOSINE_AV_BLOCK": 4.0,
    "ADENOSINE_BRADY_RECOVERY": 4.5,
    "RESTORING_NSR": 4.5,
}

# Baseline morphology & rate targets matching ECGSimulator_mk3 + progressive PR/P/HRV cues.
SUBSTATE_PARAMS: dict[str, dict[str, float]] = {
    "NSR":                      {"base_hr": 75.0,  "p_amp": 0.15, "p_ti": -0.70, "qrs_w": 0.050, "qrs_amp": 1.20, "t_amp": 0.30,  "pvc_prob": 0.00, "hrv": 0.030},
    "MILD_TACHY":               {"base_hr": 100.0, "p_amp": 0.16, "p_ti": -0.68, "qrs_w": 0.050, "qrs_amp": 1.20, "t_amp": 0.32,  "pvc_prob": 0.00, "hrv": 0.020},
    "MOD_TACHY":                {"base_hr": 130.0, "p_amp": 0.18, "p_ti": -0.65, "qrs_w": 0.048, "qrs_amp": 1.25, "t_amp": 0.35,  "pvc_prob": 0.00, "hrv": 0.010},
    "SEVERE_TACHY":             {"base_hr": 165.0, "p_amp": 0.20, "p_ti": -0.60, "qrs_w": 0.045, "qrs_amp": 1.30, "t_amp": 0.38,  "pvc_prob": 0.05, "hrv": 0.005},
    "MILD_BRADY":               {"base_hr": 55.0,  "p_amp": 0.14, "p_ti": -0.73, "qrs_w": 0.052, "qrs_amp": 1.15, "t_amp": 0.28,  "pvc_prob": 0.00, "hrv": 0.040},
    "SEVERE_BRADY":             {"base_hr": 40.0,  "p_amp": 0.12, "p_ti": -0.77, "qrs_w": 0.055, "qrs_amp": 1.10, "t_amp": 0.25,  "pvc_prob": 0.05, "hrv": 0.050},
    "EXTREME_BRADY":            {"base_hr": 28.0,  "p_amp": 0.08, "p_ti": -0.82, "qrs_w": 0.060, "qrs_amp": 1.00, "t_amp": 0.20,  "pvc_prob": 0.10, "hrv": 0.050},
    "NSR_ISOLATED_PVC":         {"base_hr": 82.0,  "p_amp": 0.15, "p_ti": -0.70, "qrs_w": 0.050, "qrs_amp": 1.20, "t_amp": 0.30,  "pvc_prob": 0.15, "hrv": 0.020},
    "FREQUENT_PVC":             {"base_hr": 95.0,  "p_amp": 0.15, "p_ti": -0.69, "qrs_w": 0.050, "qrs_amp": 1.20, "t_amp": 0.30,  "pvc_prob": 0.35, "hrv": 0.015},
    "VENTRICULAR_COUPLETS":     {"base_hr": 120.0, "p_amp": 0.14, "p_ti": -0.67, "qrs_w": 0.052, "qrs_amp": 1.20, "t_amp": 0.30,  "pvc_prob": 0.65, "hrv": 0.010},
    "VT_RUNS":                  {"base_hr": 150.0, "p_amp": 0.12, "p_ti": -0.65, "qrs_w": 0.055, "qrs_amp": 1.20, "t_amp": 0.28,  "pvc_prob": 0.80, "hrv": 0.000},
    "SUSTAINED_VT":             {"base_hr": 185.0, "p_amp": 0.00, "p_ti": -0.70, "qrs_w": 0.180, "qrs_amp": 1.30, "t_amp": -0.50, "pvc_prob": 1.00, "hrv": 0.000},
    "VT_DETERIORATING":         {"base_hr": 210.0, "p_amp": 0.00, "p_ti": -0.70, "qrs_w": 0.220, "qrs_amp": 1.15, "t_amp": -0.45, "pvc_prob": 1.00, "hrv": 0.000},
    "ADENOSINE_BRADY_RECOVERY": {"base_hr": 42.0,  "p_amp": 0.10, "p_ti": -0.78, "qrs_w": 0.050, "qrs_amp": 1.10, "t_amp": 0.25,  "pvc_prob": 0.00, "hrv": 0.030},
    "RESTORING_NSR":            {"base_hr": 62.0,  "p_amp": 0.13, "p_ti": -0.73, "qrs_w": 0.050, "qrs_amp": 1.16, "t_amp": 0.28,  "pvc_prob": 0.00, "hrv": 0.030},
    "AGONAL_ESCAPE":            {"base_hr": 15.0,  "p_amp": 0.00, "p_ti": -0.70, "qrs_w": 0.250, "qrs_amp": 0.70, "t_amp": -0.30, "pvc_prob": 1.00, "hrv": 0.000},
}

VF_PARAMS: dict[str, tuple[float, float, float]] = {
    "COARSE_VF": (0.70, 4.2, 6.5),
    "MEDIUM_VF": (0.40, 5.0, 7.5),
    "FINE_VF":   (0.15, 6.5, 9.0),
}

# Half-lives in seconds (matching ECGSimulator_mk3)
HALF_LIFE_S: dict[str, float] = {
    "adenosine": 4.0,
    "epinephrine": 150.0,
    "norepinephrine": 120.0,
    "saline": 1800.0,
}

# Rhythms where adenosine AV-nodal blockade does not override ventricular activity
NO_ADENOSINE_STATES = {"COARSE_VF", "MEDIUM_VF", "FINE_VF", "AGONAL_ESCAPE", "ASYSTOLE"}

NON_ECTOPIC_STATES = {
    "NSR",
    "MILD_TACHY",
    "MOD_TACHY",
    "MILD_BRADY",
    "ADENOSINE_BRADY_RECOVERY",
    "RESTORING_NSR",
}


@dataclass
class EngineStatus:
    timestamp_s: float
    ecg_mv: float
    heart_rate_bpm: float
    substate: str
    target_macro: str
    drugs: dict[str, float] = field(default_factory=dict)


class ECGEngine:
    def __init__(self, fs: int = 250) -> None:
        self.fs = fs
        self.dt = 1.0 / fs
        self._xfade_duration = 0.12  # 120 ms cosine-squared cross-fade on regime shift
        self.conc: dict[str, float] = {name: 0.0 for name in HALF_LIFE_S}
        self.infusion_rate: dict[str, float] = {name: 0.0 for name in HALF_LIFE_S}
        self.reset()

    def reset(self) -> None:
        """Restore clean baseline NSR at 75 bpm and clear drugs, timers, and ectopy."""
        self.elapsed_s = 0.0
        self.theta = 0.0
        self.target_macro = "NSR"
        self.substate = "NSR"
        self.dwell_s = 0.0

        self.hr = 75.0
        self.target_hr = 75.0
        self.p_amp = 0.15
        self.p_ti = -0.70
        self.qrs_width = 0.050
        self.qrs_amp = 1.20
        self.t_amp = 0.30
        self.pvc_prob = 0.0
        self.hrv_amp = 0.030

        self.is_pvc_beat = False
        self._ectopic_remaining = 0
        self._beat_rate_mult = 1.0

        self._regime = "periodic"
        self._xfade_s = self._xfade_duration
        self._xfade_start_val = 0.0
        self._last_sample = 0.0

        self.reset_drugs()

    def reset_drugs(self) -> None:
        for drug in HALF_LIFE_S:
            self.conc[drug] = 0.0
            self.infusion_rate[drug] = 0.0
        self.drug_blocked = False
        self.ade_armed = True

    def set_rhythm(self, rhythm: str) -> None:
        self.target_macro = rhythm

    def add_bolus(self, drug: str, amount: float) -> None:
        if drug in self.conc:
            self.conc[drug] += amount

    def set_infusion_rate(self, drug: str, rate: float) -> None:
        if drug in self.infusion_rate:
            self.infusion_rate[drug] = max(0.0, rate)

    def snapshot(self) -> EngineStatus:
        return EngineStatus(
            timestamp_s=self.elapsed_s,
            ecg_mv=self._last_sample,
            heart_rate_bpm=self.hr,
            substate=self.substate,
            target_macro=self.target_macro,
            drugs=dict(self.conc),
        )

    @staticmethod
    def _get_regime(substate: str) -> str:
        if substate in ("ADENOSINE_AV_BLOCK", "ASYSTOLE"):
            return "flatline"
        if "VF" in substate:
            return "vfib"
        return "periodic"

    def _transition_to(self, new_substate: str) -> None:
        if new_substate == self.substate:
            return
        prev_sub = self.substate
        new_regime = self._get_regime(new_substate)

        self.substate = new_substate
        self.dwell_s = 0.0

        # Prompt brisk escape rhythm on waking from adenosine AV block
        if prev_sub == "ADENOSINE_AV_BLOCK" and new_substate == "ADENOSINE_BRADY_RECOVERY":
            self.hr = 36.0
            self.theta = -math.pi

        if new_substate in NON_ECTOPIC_STATES:
            self._ectopic_remaining = 0
            self.is_pvc_beat = False
            self._beat_rate_mult = 1.0

        if new_substate == "NSR" and prev_sub == "RESTORING_NSR":
            self.drug_blocked = False

        if new_regime != self._regime:
            self._xfade_start_val = self._last_sample
            self._xfade_s = 0.0
            self._regime = new_regime

    def _update_pk(self, dt: float) -> None:
        for drug, t_half in HALF_LIFE_S.items():
            ke = math.log(2.0) / t_half
            decay = math.exp(-ke * dt)
            self.conc[drug] = self.conc[drug] * decay + (
                self.infusion_rate[drug] * (1.0 - decay)
            )

    def _update_fsm(self, dt: float) -> None:
        self.dwell_s += dt
        if self.conc["adenosine"] < 4.0:
            self.ade_armed = True

        # Pharmacological override: Adenosine transient complete AV nodal block
        if (
            self.conc["adenosine"] > 8.0
            and self.ade_armed
            and not self.drug_blocked
            and self.substate not in NO_ADENOSINE_STATES
        ):
            self.drug_blocked = True
            self.ade_armed = False
            self._transition_to("ADENOSINE_AV_BLOCK")
            return

        sub = self.substate
        tgt = self.target_macro
        dwell = self.dwell_s
        gate = STAGE_DWELL_S.get(sub, 0.0)
        epi_c = self.conc["epinephrine"]

        # --- Adenosine recovery pathway ---
        if sub == "ADENOSINE_AV_BLOCK":
            if dwell >= gate:
                self.target_macro = "NSR"
                self._transition_to("ADENOSINE_BRADY_RECOVERY")
        elif sub == "ADENOSINE_BRADY_RECOVERY":
            if dwell >= gate:
                self._transition_to("RESTORING_NSR")
        elif sub == "RESTORING_NSR":
            if dwell >= gate:
                self._transition_to("NSR")

        # --- Sinus base state ---
        elif sub == "NSR":
            if tgt == "TACHY":
                self._transition_to("MILD_TACHY")
            elif tgt in ("BRADY", "ASYSTOLE"):
                self._transition_to("MILD_BRADY")
            elif tgt in ("VTACH", "VFIB"):
                self._transition_to("NSR_ISOLATED_PVC")

        # --- Tachycardia cascade ---
        elif sub == "MILD_TACHY":
            if tgt in ("VTACH", "VFIB") and dwell >= 1.5:
                self._transition_to("NSR_ISOLATED_PVC")
            elif dwell >= gate:
                if tgt == "TACHY":
                    self._transition_to("MOD_TACHY")
                elif tgt in ("NSR", "BRADY", "ASYSTOLE"):
                    self._transition_to("NSR")
        elif sub == "MOD_TACHY":
            if tgt in ("VTACH", "VFIB") and dwell >= 2.0:
                self._transition_to("FREQUENT_PVC")
            elif dwell >= gate:
                if tgt == "TACHY":
                    self._transition_to("SEVERE_TACHY")
                elif tgt in ("NSR", "BRADY", "ASYSTOLE"):
                    self._transition_to("MILD_TACHY")
        elif sub == "SEVERE_TACHY":
            if tgt in ("VTACH", "VFIB") and dwell >= 2.5:
                self._transition_to("VENTRICULAR_COUPLETS")
            elif tgt in ("NSR", "BRADY", "ASYSTOLE") and dwell >= 4.0:
                self._transition_to("MOD_TACHY")

        # --- Bradycardia cascade ---
        elif sub == "MILD_BRADY":
            if tgt in ("VTACH", "VFIB") and dwell >= 1.5:
                self._transition_to("NSR_ISOLATED_PVC")
            elif dwell >= gate:
                if tgt in ("BRADY", "ASYSTOLE"):
                    self._transition_to("SEVERE_BRADY")
                elif tgt in ("NSR", "TACHY"):
                    self._transition_to("NSR")
        elif sub == "SEVERE_BRADY":
            if tgt in ("VTACH", "VFIB") and dwell >= 2.0:
                self._transition_to("NSR_ISOLATED_PVC")
            elif dwell >= gate:
                if tgt in ("BRADY", "ASYSTOLE"):
                    self._transition_to("EXTREME_BRADY")
                elif tgt in ("NSR", "TACHY"):
                    self._transition_to("MILD_BRADY")
        elif sub == "EXTREME_BRADY":
            if tgt == "ASYSTOLE" and dwell >= gate:
                self._transition_to("AGONAL_ESCAPE")
            elif tgt in ("VTACH", "VFIB") and dwell >= 2.5:
                self._transition_to("NSR_ISOLATED_PVC")
            elif tgt in ("NSR", "TACHY") and dwell >= 4.0:
                self._transition_to("SEVERE_BRADY")

        # --- Ventricular irregularity & VT progression ---
        elif sub == "NSR_ISOLATED_PVC":
            if dwell >= gate:
                if tgt in ("VTACH", "VFIB"):
                    self._transition_to("FREQUENT_PVC")
                elif tgt == "TACHY":
                    self._transition_to("MILD_TACHY")
                elif tgt in ("BRADY", "ASYSTOLE"):
                    self._transition_to("MILD_BRADY")
                else:
                    self._transition_to("NSR")
        elif sub == "FREQUENT_PVC":
            if dwell >= gate:
                if tgt in ("VTACH", "VFIB"):
                    self._transition_to("VENTRICULAR_COUPLETS")
                else:
                    self._transition_to("NSR_ISOLATED_PVC")
        elif sub == "VENTRICULAR_COUPLETS":
            if dwell >= gate:
                if tgt in ("VTACH", "VFIB"):
                    self._transition_to("VT_RUNS")
                else:
                    self._transition_to("FREQUENT_PVC")
        elif sub == "VT_RUNS":
            if dwell >= gate:
                if tgt in ("VTACH", "VFIB"):
                    self._transition_to("SUSTAINED_VT")
                else:
                    self._transition_to("VENTRICULAR_COUPLETS")
        elif sub == "SUSTAINED_VT":
            if tgt in ("VFIB", "ASYSTOLE") and dwell >= gate:
                self._transition_to("VT_DETERIORATING")
            elif tgt in ("NSR", "TACHY", "BRADY") and dwell >= 3.0:
                self._transition_to("VT_RUNS")

        # --- Deterioration into VFib & Asystole (plus ACLS epinephrine rescue) ---
        elif sub == "VT_DETERIORATING":
            if tgt in ("VFIB", "ASYSTOLE") and dwell >= gate:
                self._transition_to("COARSE_VF")
            elif tgt in ("NSR", "TACHY", "BRADY", "VTACH") and dwell >= 2.5:
                self._transition_to("SUSTAINED_VT")
        elif sub == "COARSE_VF":
            if tgt in ("NSR", "TACHY", "BRADY", "VTACH") and dwell >= 2.0:
                self._transition_to("VT_DETERIORATING")
            elif dwell >= gate:
                self._transition_to("MEDIUM_VF")
        elif sub == "MEDIUM_VF":
            if epi_c > 15.0 and dwell >= 2.5:
                self._transition_to("COARSE_VF")
            elif tgt in ("NSR", "TACHY", "BRADY", "VTACH") and dwell >= 2.0:
                self._transition_to("COARSE_VF")
            elif dwell >= gate:
                self._transition_to("FINE_VF")
        elif sub == "FINE_VF":
            if epi_c > 18.0 and dwell >= 2.5:
                self._transition_to("MEDIUM_VF")
            elif tgt in ("NSR", "TACHY", "BRADY", "VTACH") and dwell >= 2.0:
                self._transition_to("MEDIUM_VF")
            elif dwell >= gate:
                self._transition_to("ASYSTOLE")
        elif sub == "AGONAL_ESCAPE":
            if tgt in ("NSR", "TACHY", "BRADY", "VTACH") and dwell >= 2.0:
                self._transition_to("EXTREME_BRADY")
            elif tgt == "VFIB" and dwell >= 2.0:
                self._transition_to("FINE_VF")
            elif dwell >= gate:
                self._transition_to("ASYSTOLE")
        elif sub == "ASYSTOLE":
            if epi_c > 22.0 and dwell >= 2.0:
                self._transition_to("AGONAL_ESCAPE")
            elif tgt in ("NSR", "TACHY", "BRADY", "VTACH", "VFIB") and dwell >= 1.5:
                self._transition_to("AGONAL_ESCAPE")

    def _morph_parameters(self, dt: float) -> None:
        params = SUBSTATE_PARAMS.get(self.substate)
        epi_c = self.conc["epinephrine"]
        nor_c = self.conc["norepinephrine"]
        sal_c = self.conc["saline"]

        if params is not None:
            base_hr = params["base_hr"]
            # Sigmoidal Hill equations matching ECGSimulator_mk3
            delta_hr_epi = (
                55.0 * (epi_c**1.5) / (12.0**1.5 + epi_c**1.5) if epi_c > 0 else 0.0
            )
            delta_hr_nor = (
                22.0 * (nor_c**1.5) / (10.0**1.5 + nor_c**1.5) if nor_c > 0 else 0.0
            )
            saline_supp = (
                (base_hr - 75.0) * 0.70 * (sal_c / (20.0 + sal_c))
                if base_hr > 75.0 and sal_c > 0
                else 0.0
            )

            self.target_hr = max(
                10.0, base_hr + delta_hr_epi + delta_hr_nor - saline_supp
            )
            target_p_amp = params["p_amp"]
            target_p_ti = params["p_ti"]
            target_qrs_w = params["qrs_w"]
            target_qrs_amp = (
                params["qrs_amp"]
                + 0.35 * (epi_c / (15.0 + epi_c))
                + 0.15 * (nor_c / (15.0 + nor_c))
            )
            target_t_amp = params["t_amp"] + 0.20 * (epi_c / (15.0 + epi_c))
            target_pvc = params["pvc_prob"]
            if any(tag in self.substate for tag in ("TACHY", "PVC", "COUPLETS")):
                target_pvc = min(
                    1.0, target_pvc + 0.20 * (epi_c / (25.0 + epi_c))
                )
            self.pvc_prob = target_pvc
            self.hrv_amp = params["hrv"]
        else:
            # VF / Asystole / Adenosine AV Block
            self.target_hr = 0.0
            target_p_amp = 0.0
            target_p_ti = -0.70
            target_qrs_w = 0.050
            target_qrs_amp = 1.20
            target_t_amp = 0.30
            self.pvc_prob = 0.0
            self.hrv_amp = 0.0

        # Sampling-rate-independent exponential smoothing (seconds time constants)
        tau_hr = 0.8 if self.target_hr == 0.0 else (
            2.5
            if self.substate in ("ADENOSINE_BRADY_RECOVERY", "RESTORING_NSR")
            else 3.0
        )
        alpha_hr = 1.0 - math.exp(-dt / tau_hr)
        alpha_morph = 1.0 - math.exp(-dt / 1.2)

        self.hr += alpha_hr * (self.target_hr - self.hr)
        self.p_amp += alpha_morph * (target_p_amp - self.p_amp)
        self.p_ti += alpha_morph * (target_p_ti - self.p_ti)
        self.qrs_width += alpha_morph * (target_qrs_w - self.qrs_width)
        self.qrs_amp += alpha_morph * (target_qrs_amp - self.qrs_amp)
        self.t_amp += alpha_morph * (target_t_amp - self.t_amp)

    def _on_beat_wrap(self) -> None:
        sub = self.substate
        if sub in ("SUSTAINED_VT", "VT_DETERIORATING", "AGONAL_ESCAPE"):
            self.is_pvc_beat = True
            self._beat_rate_mult = 1.0
        elif self._ectopic_remaining > 0:
            self.is_pvc_beat = True
            self._ectopic_remaining -= 1
            self._beat_rate_mult = 1.25
        elif random.random() < self.pvc_prob:
            if sub == "VENTRICULAR_COUPLETS":
                burst = 2
            elif sub == "VT_RUNS":
                burst = random.randint(3, 5)
            else:
                burst = 1
            self.is_pvc_beat = True
            self._ectopic_remaining = burst - 1
            self._beat_rate_mult = 1.35  # Premature coupling
        else:
            if self.is_pvc_beat:
                self._beat_rate_mult = 0.72  # Full compensatory pause after PVC/burst
            else:
                self._beat_rate_mult = 1.0 + self.hrv_amp * math.sin(
                    2.0 * math.pi * 0.25 * self.elapsed_s
                )
            self.is_pvc_beat = False

    def _synthesize_raw(self, dt: float) -> float:
        sub = self.substate

        # 1. Flatline regimes (complete AV block / asystole)
        if self._regime == "flatline":
            return random.gauss(0.0, 0.015)

        # 2. Chaotic Ventricular Fibrillation family
        if self._regime == "vfib":
            amp, f1, f2 = VF_PARAMS[sub]
            epi_c = self.conc["epinephrine"]
            amp *= 1.0 + 0.5 * (epi_c / (20.0 + epi_c))
            t_s = self.elapsed_s
            return amp * (
                0.6 * math.sin(2.0 * math.pi * f1 * t_s + math.sin(2.0 * math.pi * 1.1 * t_s))
                + 0.4 * math.sin(2.0 * math.pi * f2 * t_s)
                + random.gauss(0.0, 0.15)
            )

        # 3. Periodic McSharry Gaussian limit-cycle oscillator (Sinus / PVC / VT / Agonal)
        eff_hr = max(self.hr * self._beat_rate_mult, 1.0)
        w = 2.0 * math.pi * eff_hr / 60.0
        self.theta += w * dt
        if self.theta > math.pi:
            self.theta -= 2.0 * math.pi
            self._on_beat_wrap()

        if sub in ("SUSTAINED_VT", "VT_DETERIORATING", "AGONAL_ESCAPE"):
            amp_scale = (
                0.80 + 0.25 * math.sin(2.0 * math.pi * 0.7 * self.elapsed_s)
                if sub == "VT_DETERIORATING"
                else 1.0
            )
            waves = (
                (-0.40 * amp_scale, -0.20, 0.12),
                (self.qrs_amp * amp_scale, 0.00, self.qrs_width),
                (-0.60 * amp_scale, 0.20, 0.18),
                (self.t_amp * amp_scale, 0.55, 0.35),
            )
        elif self.is_pvc_beat:
            qrs_w = max(self.qrs_width, 0.16)
            waves = (
                (-0.40, -0.20, 0.12),
                (1.30, 0.00, qrs_w),
                (-0.60, 0.20, 0.18),
                (-0.50, 0.55, 0.35),
            )
        else:
            waves = (
                (self.p_amp, self.p_ti, 0.12),
                (-0.20, -0.15, 0.04),
                (self.qrs_amp, 0.00, self.qrs_width),
                (-0.30, 0.15, 0.06),
                (self.t_amp, 0.75, 0.24),
            )

        y = 0.0
        for amp, center, width in waves:
            dtheta = (self.theta - center + math.pi) % (2.0 * math.pi) - math.pi
            y += amp * math.exp(-(dtheta**2) / (2.0 * width**2))

        # Continuous respiratory baseline wander (~15 breaths/min) + subtle EMG noise
        y += 0.04 * math.sin(2.0 * math.pi * 0.25 * self.elapsed_s)
        y += random.gauss(0.0, 0.012)
        return y

    def step(self, dt: float | None = None) -> EngineStatus:
        step_dt = self.dt if dt is None else dt
        self.elapsed_s += step_dt
        self._update_pk(step_dt)
        self._update_fsm(step_dt)
        self._morph_parameters(step_dt)

        z_next = self._synthesize_raw(step_dt)

        # 120 ms cosine-squared cross-fade when switching between oscillator/VFib/flatline
        if self._xfade_s < self._xfade_duration:
            self._xfade_s = min(self._xfade_s + step_dt, self._xfade_duration)
            frac = self._xfade_s / self._xfade_duration
            z_prev = self._xfade_start_val * math.exp(-self._xfade_s / 0.08)
            z_out = (math.cos(0.5 * math.pi * frac) ** 2) * z_prev + (
                math.sin(0.5 * math.pi * frac) ** 2
            ) * z_next
        else:
            z_out = z_next

        self._last_sample = z_out
        return self.snapshot()