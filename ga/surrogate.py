"""
Surrogate-Assisted Genetic Algorithm Pre-Screener (Phase 2C)
============================================================
Trains a lightweight tabular regression ensemble on static deck features
(grade curve, trigger ratios, role counts, card copy counts) from historical
`reports/*_history.json` archives and ongoing GA generations, then pre-screens
oversampled candidate pools before Stage 1 Monte Carlo evaluation.

Uses scikit-learn RandomForestRegressor if installed, and falls back seamlessly
to a deterministic pure-NumPy Bagged CART Forest + L2 Ridge Regression ensemble
(zero extra third-party dependencies required).
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

import config
from heuristics.policy_params import DEFAULT_POLICY_PARAMS, PolicyParams


def extract_deck_static_features(
    main_deck: Dict[str, int],
    cards_db: Dict[str, Any],
    flex_card_names: Sequence[str] = (),
) -> np.ndarray:
    """
    Extracts a deterministic numeric feature vector from a 50-card main deck:
    - 16 deck-agnostic structural features (grade curve, trigger split, roles, power/shield)
    - len(flex_card_names) card-specific copy counts (when provided)
    """
    g_counts = [0.0, 0.0, 0.0, 0.0, 0.0]  # G0, G1, G2, G3, G4+
    t_crit = 0.0
    t_front = 0.0
    t_draw = 0.0
    t_heal = 0.0
    t_ot = 0.0
    sentinel_cnt = 0.0
    blitz_cnt = 0.0
    normal_ord_cnt = 0.0
    regalis_cnt = 0.0
    unit_cnt = 0.0
    total_power = 0.0
    total_shield = 0.0

    for name, raw_cnt in main_deck.items():
        cnt = float(raw_cnt)
        if cnt <= 0:
            continue
        info = cards_db.get(name)
        if info is None:
            try:
                info = config.get_card_info(name, cards_db)
            except Exception:
                info = {"grade": 0, "power": 0, "shield": 0, "type": "Normal Unit"}

        gr = int(info.get("grade", 0))
        g_counts[min(4, max(0, gr))] += cnt
        ctype = str(info.get("type", ""))
        pwr = float(info.get("power", 0))
        sh = float(info.get("shield", 0))

        if "Trigger" in ctype:
            if sh >= 50000 or "OverTrigger" in ctype or "OverTrigger" in name:
                t_ot += cnt
            elif "Critical" in ctype or "Crit" in name:
                t_crit += cnt
            elif "Front" in ctype or "Front" in name:
                t_front += cnt
            elif "Draw" in ctype or "Draw" in name:
                t_draw += cnt
            elif "Heal" in ctype or "Heal" in name:
                t_heal += cnt
        if "Sentinel" in ctype or "Elementaria" in name or "清浄の盾" in name:
            sentinel_cnt += cnt
        if "Blitz Order" in ctype:
            blitz_cnt += cnt
        elif "Normal Order" in ctype:
            normal_ord_cnt += cnt
        if "Regalis" in ctype or "Twincast" in name or "Fire Regalis" in name or "Primordial Heartblaze" in name:
            regalis_cnt += cnt
        if "Unit" in ctype:
            unit_cnt += cnt
            total_power += pwr * cnt
            total_shield += sh * cnt

    avg_pwr = (total_power / unit_cnt / 10000.0) if unit_cnt > 0 else 0.0
    avg_sh = (total_shield / unit_cnt / 10000.0) if unit_cnt > 0 else 0.0

    base_feats = [
        g_counts[0] / 50.0,
        g_counts[1] / 50.0,
        g_counts[2] / 50.0,
        g_counts[3] / 50.0,
        g_counts[4] / 50.0,
        t_crit / 16.0,
        t_front / 16.0,
        t_draw / 16.0,
        t_heal / 16.0,
        t_ot,
        sentinel_cnt / 4.0,
        blitz_cnt / 8.0,
        normal_ord_cnt / 8.0,
        regalis_cnt,
        avg_pwr,
        avg_sh,
    ]
    if flex_card_names:
        base_feats.extend(float(main_deck.get(cn, 0)) / 4.0 for cn in flex_card_names)
    return np.asarray(base_feats, dtype=np.float64)


def load_history_training_samples(
    history_paths: Sequence[str | Path],
    cards_db: Dict[str, Any],
    flex_card_names: Sequence[str] = (),
) -> Tuple[List[np.ndarray], List[float]]:
    """Extracts `(feature_vector, fitness)` training pairs from `reports/*_history.json` archives."""
    xs: List[np.ndarray] = []
    ys: List[float] = []
    seen_decks: Dict[Tuple[Tuple[str, int], ...], List[float]] = {}

    for raw_p in history_paths:
        p = Path(raw_p)
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue

        champ_prof = data.get("champion_profile") or {}
        champ_deck = champ_prof.get("main_deck")
        champ_fit = data.get("champion_fitness")
        if isinstance(champ_deck, dict) and isinstance(champ_fit, (int, float)):
            key = tuple(sorted((k, int(v)) for k, v in champ_deck.items() if int(v) > 0))
            seen_decks.setdefault(key, []).append(float(champ_fit))

        for gen_rec in data.get("generations", []):
            g_deck = gen_rec.get("best_main_deck")
            g_fit = gen_rec.get("best_fitness")
            if isinstance(g_deck, dict) and isinstance(g_fit, (int, float)):
                key = tuple(sorted((k, int(v)) for k, v in g_deck.items() if int(v) > 0))
                seen_decks.setdefault(key, []).append(float(g_fit))

    for deck_key, fits in seen_decks.items():
        deck_dict = dict(deck_key)
        xs.append(extract_deck_static_features(deck_dict, cards_db, flex_card_names))
        ys.append(sum(fits) / len(fits))

    return xs, ys


class _NumpyCARTNode:
    __slots__ = ("feature_idx", "threshold", "left", "right", "value")

    def __init__(
        self,
        value: float,
        feature_idx: int = -1,
        threshold: float = 0.0,
        left: Optional["_NumpyCARTNode"] = None,
        right: Optional["_NumpyCARTNode"] = None,
    ):
        self.value = value
        self.feature_idx = feature_idx
        self.threshold = threshold
        self.left = left
        self.right = right


def _build_cart_tree(
    X: np.ndarray,
    y: np.ndarray,
    rng: np.random.Generator,
    depth: int,
    max_depth: int,
    min_samples_leaf: int,
    max_features: int,
) -> _NumpyCARTNode:
    n_samples, n_feats = X.shape
    mean_val = float(np.mean(y))
    if depth >= max_depth or n_samples < 2 * min_samples_leaf or float(np.var(y)) < 1e-10:
        return _NumpyCARTNode(value=mean_val)

    feat_indices = rng.choice(n_feats, size=min(max_features, n_feats), replace=False)
    best_sse = float(np.sum((y - mean_val) ** 2))
    best_feat = -1
    best_thr = 0.0

    for f_idx in feat_indices:
        col = X[:, f_idx]
        uniq = np.unique(col)
        if len(uniq) <= 1:
            continue
        # Test midpoints between sorted unique values (capped for speed)
        mids = 0.5 * (uniq[:-1] + uniq[1:])
        if len(mids) > 12:
            sel = np.linspace(0, len(mids) - 1, 12, dtype=int)
            mids = mids[sel]
        for thr in mids:
            left_mask = col <= thr
            n_l = int(np.sum(left_mask))
            n_r = n_samples - n_l
            if n_l < min_samples_leaf or n_r < min_samples_leaf:
                continue
            y_l = y[left_mask]
            y_r = y[~left_mask]
            sse = float(np.sum((y_l - np.mean(y_l)) ** 2) + np.sum((y_r - np.mean(y_r)) ** 2))
            if sse < best_sse - 1e-12:
                best_sse = sse
                best_feat = int(f_idx)
                best_thr = float(thr)

    if best_feat < 0:
        return _NumpyCARTNode(value=mean_val)

    left_mask = X[:, best_feat] <= best_thr
    left_node = _build_cart_tree(X[left_mask], y[left_mask], rng, depth + 1, max_depth, min_samples_leaf, max_features)
    right_node = _build_cart_tree(X[~left_mask], y[~left_mask], rng, depth + 1, max_depth, min_samples_leaf, max_features)
    return _NumpyCARTNode(
        value=mean_val,
        feature_idx=best_feat,
        threshold=best_thr,
        left=left_node,
        right=right_node,
    )


def _predict_cart_tree(node: _NumpyCARTNode, x: np.ndarray) -> float:
    cur = node
    while cur.feature_idx >= 0 and cur.left is not None and cur.right is not None:
        if x[cur.feature_idx] <= cur.threshold:
            cur = cur.left
        else:
            cur = cur.right
    return cur.value


class DeckSurrogateModel:
    """
    Tabular surrogate regressor predicting candidate deck fitness prior to
    Stage 1 Monte Carlo simulation. Automatically uses scikit-learn if present,
    otherwise runs a deterministic NumPy Random Forest + L2 Ridge blend.
    """

    def __init__(
        self,
        cards_db: Optional[Dict[str, Any]] = None,
        flex_card_names: Sequence[str] = (),
        min_samples: int = 12,
        n_estimators: int = 24,
        max_depth: int = 4,
        ridge_alpha: float = 2.0,
        seed: int = 42,
        include_policy_params: bool = False,
    ):
        self.cards_db = cards_db if cards_db is not None else config.load_card_database()["cards"]
        self.flex_card_names = tuple(flex_card_names)
        self.min_samples = max(4, min_samples)
        self.n_estimators = max(4, n_estimators)
        self.max_depth = max(2, max_depth)
        self.ridge_alpha = max(1e-4, ridge_alpha)
        self.seed = seed
        self.include_policy_params = bool(include_policy_params)

        self._samples_by_sig: Dict[Any, Tuple[np.ndarray, float]] = {}
        self._is_fitted: bool = False
        self._backend: str = "unfitted"
        self._sk_model: Any = None
        self._trees: List[_NumpyCARTNode] = []
        self._feat_mean: Optional[np.ndarray] = None
        self._feat_std: Optional[np.ndarray] = None
        self._ridge_w: Optional[np.ndarray] = None
        self._ridge_b: float = 0.0

    @property
    def sample_count(self) -> int:
        return len(self._samples_by_sig)

    @property
    def is_ready(self) -> bool:
        return self._is_fitted and self.sample_count >= self.min_samples

    def _featurize_deck_and_theta(
        self,
        main_deck: Dict[str, int],
        policy_params: Optional[PolicyParams] = None,
    ) -> np.ndarray:
        deck_feat = extract_deck_static_features(main_deck, self.cards_db, self.flex_card_names)
        if not self.include_policy_params:
            return deck_feat
        pp = policy_params if isinstance(policy_params, PolicyParams) else DEFAULT_POLICY_PARAMS
        theta_feat = np.asarray(pp.to_normalized_vector(), dtype=np.float64)
        return np.concatenate([deck_feat, theta_feat])

    def add_main_deck_sample(
        self,
        main_deck: Dict[str, int],
        fitness: float,
        policy_params: Optional[PolicyParams] = None,
    ) -> None:
        deck_key = tuple(sorted((k, int(v)) for k, v in main_deck.items() if int(v) > 0))
        if self.include_policy_params:
            pp = policy_params if isinstance(policy_params, PolicyParams) else DEFAULT_POLICY_PARAMS
            theta_key = tuple(round(v, 3) for v in pp.to_vector())
            key: Any = (deck_key, theta_key)
        else:
            key = deck_key
        feat = self._featurize_deck_and_theta(main_deck, policy_params=policy_params)
        prev = self._samples_by_sig.get(key)
        if prev is None:
            self._samples_by_sig[key] = (feat, float(fitness))
        else:
            self._samples_by_sig[key] = (feat, 0.5 * prev[1] + 0.5 * float(fitness))

    def warm_start_from_history(self, history_paths: Sequence[str | Path]) -> int:
        xs, ys = load_history_training_samples(history_paths, self.cards_db, self.flex_card_names)
        default_theta = np.asarray(DEFAULT_POLICY_PARAMS.to_normalized_vector(), dtype=np.float64)
        added = 0
        for idx, (x, y) in enumerate(zip(xs, ys)):
            feat = np.concatenate([x, default_theta]) if self.include_policy_params else x
            syn_key: Any = ((("__hist__", idx),), ()) if self.include_policy_params else (("__hist__", idx),)
            self._samples_by_sig[syn_key] = (feat, float(y))
            added += 1
        if self.sample_count >= self.min_samples:
            self.fit()
        return added

    def update_from_results(self, results: Sequence[Any]) -> None:
        for res in results:
            pp = getattr(res.chromosome, "policy_params", None)
            self.add_main_deck_sample(
                res.chromosome.to_main_deck(),
                float(res.fitness),
                policy_params=pp,
            )
        if self.sample_count >= self.min_samples:
            self.fit()

    def fit(self) -> bool:
        if self.sample_count < self.min_samples:
            self._is_fitted = False
            return False

        ordered_items = [self._samples_by_sig[k] for k in sorted(self._samples_by_sig.keys(), key=repr)]
        X = np.vstack([it[0] for it in ordered_items])
        y = np.asarray([it[1] for it in ordered_items], dtype=np.float64)

        # Optional sklearn backend if installed
        try:
            from sklearn.ensemble import RandomForestRegressor  # type: ignore

            model = RandomForestRegressor(
                n_estimators=self.n_estimators,
                max_depth=self.max_depth,
                min_samples_leaf=2,
                random_state=self.seed,
            )
            model.fit(X, y)
            self._sk_model = model
            self._backend = "sklearn_rf"
            self._is_fitted = True
            return True
        except Exception:
            self._sk_model = None

        # Pure-NumPy deterministic Bagged CART Forest + Standardized L2 Ridge blend
        rng = np.random.default_rng(self.seed + self.sample_count)
        n_samples, n_feats = X.shape

        # 1. Standardized Ridge Regression
        mean_x = np.mean(X, axis=0)
        std_x = np.std(X, axis=0)
        std_x = np.where(std_x < 1e-8, 1.0, std_x)
        Xn = (X - mean_x) / std_x
        y_mean = float(np.mean(y))
        yc = y - y_mean
        gram = Xn.T @ Xn + self.ridge_alpha * np.eye(n_feats, dtype=np.float64)
        self._ridge_w = np.linalg.solve(gram, Xn.T @ yc)
        self._ridge_b = y_mean
        self._feat_mean = mean_x
        self._feat_std = std_x

        # 2. Bagged CART Trees
        max_f = max(2, int(np.sqrt(n_feats)))
        trees: List[_NumpyCARTNode] = []
        for _ in range(self.n_estimators):
            boot_idx = rng.integers(0, n_samples, size=n_samples)
            trees.append(
                _build_cart_tree(
                    X[boot_idx],
                    y[boot_idx],
                    rng=rng,
                    depth=0,
                    max_depth=self.max_depth,
                    min_samples_leaf=2,
                    max_features=max_f,
                )
            )
        self._trees = trees
        self._backend = "numpy_rf_ridge"
        self._is_fitted = True
        return True

    def predict_chromosomes(self, chromosomes: Sequence[Any]) -> List[float]:
        if not chromosomes:
            return []
        if not self.is_ready:
            return [0.5] * len(chromosomes)

        X = np.vstack(
            [
                self._featurize_deck_and_theta(
                    c.to_main_deck(),
                    policy_params=getattr(c, "policy_params", None),
                )
                for c in chromosomes
            ]
        )
        if self._backend == "sklearn_rf" and self._sk_model is not None:
            return [float(v) for v in self._sk_model.predict(X)]

        assert self._feat_mean is not None and self._feat_std is not None and self._ridge_w is not None
        Xn = (X - self._feat_mean) / self._feat_std
        ridge_preds = Xn @ self._ridge_w + self._ridge_b

        tree_preds = np.zeros(len(chromosomes), dtype=np.float64)
        for i in range(len(chromosomes)):
            xi = X[i]
            tree_preds[i] = sum(_predict_cart_tree(t, xi) for t in self._trees) / len(self._trees)

        blended = 0.65 * tree_preds + 0.35 * ridge_preds
        return [float(v) for v in blended]

    def prescreen_candidates(
        self,
        candidates: Sequence[Any],
        target_count: int,
        rng: random.Random,
        explore_ratio: float = 0.25,
    ) -> List[Any]:
        """
        Screens an oversampled pool of candidate chromosomes down to `target_count`
        by picking top surrogate-predicted decks plus an exploration quota.
        """
        if len(candidates) <= target_count:
            return list(candidates)
        if not self.is_ready:
            return list(candidates[:target_count])

        preds = self.predict_chromosomes(candidates)
        scored = sorted(
            range(len(candidates)),
            key=lambda i: (preds[i], -i),
            reverse=True,
        )

        n_explore = max(0, min(target_count - 1, int(round(target_count * explore_ratio))))
        n_exploit = target_count - n_explore

        selected_idx: List[int] = []
        seen_sigs = set()
        for idx in scored:
            if len(selected_idx) >= n_exploit:
                break
            sig = candidates[idx].signature()
            if sig in seen_sigs:
                continue
            seen_sigs.add(sig)
            selected_idx.append(idx)

        remaining = [idx for idx in scored if idx not in set(selected_idx)]
        rng.shuffle(remaining)
        for idx in remaining:
            if len(selected_idx) >= target_count:
                break
            sig = candidates[idx].signature()
            if sig in seen_sigs:
                continue
            seen_sigs.add(sig)
            selected_idx.append(idx)

        # Fallback if duplicates prevented filling target_count
        if len(selected_idx) < target_count:
            for idx in scored:
                if len(selected_idx) >= target_count:
                    break
                if idx not in selected_idx:
                    selected_idx.append(idx)

        return [candidates[i] for i in selected_idx]
