"""Metin parçalarını fişteki satırlara dizme.

Yazı tanıma "TOPLAM" ile "*118,40" parçalarını ayrı ayrı verir. Fiş elde
tutulurken eğik ve hafif perspektifli çekildiği için aynı satırdaki iki parçanın
yüksekliği fotoğrafta farklıdır. Bu yüzden önce yazının eğimi bulunur, sonra her
parça kendi satırının doğrultusu izlenerek solundaki parçaya bağlanır.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

# Parça, satırın doğrultusundan yüksekliğinin bu oranından fazla sapmamalı.
ROW_TOLERANCE = 0.62
MIN_BOXES_FOR_TREND = 6


@dataclass(frozen=True)
class TextBox:
    """Fotoğrafta tanınan bir metin parçası (uzunluklar piksel, açı radyan).

    ``index`` telefonun gönderdiği sıradır; onay ekranında tutarın fotoğraftaki
    yeri bununla gösterilir.
    """

    text: str
    cx: float
    cy: float
    width: float
    height: float
    angle: float = 0.0
    score: float = 1.0
    index: int = -1


@dataclass
class Row:
    """Fişteki bir satır; parçalar soldan sağa sıralıdır."""

    boxes: list[TextBox] = field(default_factory=list)

    @property
    def text(self) -> str:
        """Satırın bütün metni."""
        return " ".join(box.text for box in self.boxes)

    @property
    def height(self) -> float:
        """Satırdaki en yüksek parçanın yüksekliği (yazı büyüklüğü)."""
        return max(box.height for box in self.boxes)

    @property
    def score(self) -> float:
        """Tanımanın satırdaki en düşük güveni."""
        return min(box.score for box in self.boxes)


class SlopeField:
    """Yazının eğimini fotoğrafın her noktasında kestirir.

    Genel eğim konuma bağlı bir düzlemdir (a + b·x + c·y); bu, eğik ve perspektifli
    çekimi açıklar. Üstüne yakındaki parçaların bu düzlemden sapması eklenir; bu da
    buruşuk kâğıttaki yerel dalgayı açıklar.
    """

    def __init__(self, boxes: Sequence[TextBox]) -> None:
        self._x = np.array([box.cx for box in boxes])
        self._y = np.array([box.cy for box in boxes])
        self._weight = np.array([box.width for box in boxes])
        angles = np.array([box.angle for box in boxes])
        # Aykırı açılar (kısa sayılar, lekeler) ağırlıklı ortancadan uzaklığa göre atılır.
        order = np.argsort(angles)
        cumulative = np.cumsum(self._weight[order])
        middle = float(angles[order][np.searchsorted(cumulative, cumulative[-1] / 2)])
        near = np.abs(angles - middle) < math.radians(8)
        self._weight = np.where(near, self._weight, 0.0)
        slopes = np.tan(np.where(near, angles, middle))
        design = np.stack([np.ones_like(self._x), self._x, self._y], axis=1)
        if near.sum() >= MIN_BOXES_FOR_TREND:
            root = np.sqrt(self._weight)[:, None]
            solution, *_ = np.linalg.lstsq(design * root, slopes[:, None] * root, rcond=None)
            self._plane = solution[:, 0]
        else:
            self._plane = np.array([math.tan(middle), 0.0, 0.0])
        self._residual = slopes - design @ self._plane
        self._reach_y = 3 * float(np.median([box.height for box in boxes]))
        self._reach_x = 0.25 * float(max(np.ptp(self._x), 1.0))

    def at(self, x: float, y: float) -> float:
        """Verilen noktadaki eğim (dy/dx)."""
        distance = ((self._x - x) / self._reach_x) ** 2 + ((self._y - y) / self._reach_y) ** 2
        weights = self._weight * np.exp(-distance / 2)
        # Yakında az yazı varsa düzleme güvenilir (ön ağırlık, tipik bir parça kadar).
        prior = float(np.median(self._weight)) or 1.0
        local = float((weights * self._residual).sum() / (weights.sum() + prior))
        a, b, c = self._plane
        return float(a + b * x + c * y) + local

    def follow(self, x: float, y: float, target_x: float) -> float:
        """(x, y) noktasındaki satırı ``target_x`` konumuna kadar izler, oradaki y'yi verir."""
        steps = 6
        step = (target_x - x) / steps
        for _ in range(steps):
            y += self.at(x + step / 2, y) * step
            x += step
        return y


def group_rows(boxes: Sequence[TextBox]) -> list[Row]:
    """Parçaları satırlara ayırır; satırlar yukarıdan aşağıya sıralıdır."""
    usable = [box for box in boxes if box.text.strip() and box.width > 0 and box.height > 0]
    if not usable:
        return []
    slopes = SlopeField(usable)
    rows: list[Row] = []
    for box in sorted(usable, key=lambda item: item.cx - item.width / 2):
        best: Row | None = None
        best_gap = math.inf
        for row in rows:
            last = row.boxes[-1]
            # Aynı satırdaki parçalar üst üste binmez; binen parça başka satırdadır.
            if box.cx - box.width / 2 < last.cx + last.width / 2 - 0.6 * last.height:
                continue
            # İki yönden izlenir; ortalaması tek yönlü sapmayı dengeler.
            forward = slopes.follow(last.cx, last.cy, box.cx) - box.cy
            backward = last.cy - slopes.follow(box.cx, box.cy, last.cx)
            expected = box.cy + (forward + backward) / 2
            gap = abs(box.cy - expected) / min(box.height, last.height)
            if gap < best_gap:
                best_gap, best = gap, row
        if best is not None and best_gap < ROW_TOLERANCE:
            best.boxes.append(box)
        else:
            rows.append(Row([box]))

    center = sum(box.cx for box in usable) / len(usable)

    def height_at_center(row: Row) -> float:
        first = row.boxes[0]
        return slopes.follow(first.cx, first.cy, center)

    return sorted(rows, key=height_at_center)
