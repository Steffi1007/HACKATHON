from collections import Counter


def metrics(pairs):
    pairs = list(pairs)
    labels = ("free", "occupied")
    matrix = {true: {pred: 0 for pred in (*labels, "unknown")} for true in (*labels, "unknown")}
    for actual, predicted in pairs:
        matrix[actual][predicted] += 1
    scores = {}
    for label in labels:
        tp = matrix[label][label]
        predicted = sum(matrix[x][label] for x in labels)
        actual = sum(matrix[label].values())
        precision = tp / predicted if predicted else None
        recall = tp / actual if actual else None
        scores[label] = {"precision": precision, "recall": recall,
                         "f1": 2 * tp / (predicted + actual) if predicted + actual else None,
                         "support": actual}
    f1 = [v["f1"] for v in scores.values() if v["f1"] is not None]
    false_free = matrix["occupied"]["free"]
    free = matrix["free"]["free"] + false_free
    unknown = sum(matrix[true]["unknown"] for true in labels)
    evaluated = sum(sum(matrix[true].values()) for true in labels)
    return {"matrix": matrix, "classes": scores, "macro_f1": sum(f1) / len(f1) if f1 else None,
            "evaluated": evaluated, "unknown_truth": sum(matrix["unknown"].values()),
            "unknown_predictions": unknown, "unknown_rate": unknown / evaluated if evaluated else None,
            "false_free": {"count": false_free, "denominator": free,
                           "rate": false_free / free if free else None}}


class Stabilizer:
    def __init__(self, confirmations=3):
        self.confirmations = confirmations
        self.pending = {}

    def update(self, place, label):
        previous, count = self.pending.get(place, (None, 0))
        count = count + 1 if previous == label else 1
        self.pending[place] = label, count
        # A previous free observation stops qualifying at the first contradictory sample.
        return label if count >= self.confirmations else "unknown"
