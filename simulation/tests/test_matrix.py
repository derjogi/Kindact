import json

import pandas as pd
import pytest

from scripts.community_matrix import collect, matrix, run


def test_matrix_size_and_resumption(tmp_path):
    assert sum(1 for _ in matrix()) == 10_500
    run(tmp_path, first=1, last=1)
    p = tmp_path / 'batch-00001.json'
    when = p.stat().st_mtime_ns
    run(tmp_path, first=1, last=1)
    assert p.stat().st_mtime_ns == when
    collect(tmp_path)
    assert len(pd.read_csv(tmp_path / 'completed.csv')) == 3
    r = json.loads(p.read_text())
    r['settings']['seed'] = 1
    p.write_text(json.dumps(r))
    with pytest.raises(ValueError):
        run(tmp_path, first=1, last=1)
