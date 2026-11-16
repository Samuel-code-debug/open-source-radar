import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('import_cloud',Path(__file__).resolve().parents[2]/'scripts/import_cloud.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

def test_import_batches_keep_records_and_convert_sqlite_booleans():
    rows=[{'id':i,'favorite':i%2,'manual_category':0} for i in range(61)]
    chunks=list(module.batches(rows))
    assert list(map(len,chunks))==[25,25,11]
    assert [r['id'] for chunk in chunks for r in chunk]==list(range(61))
    assert chunks[0][1]['favorite'] is True
    assert rows[1]['favorite']==1

def test_import_rejects_oversized_record_without_truncation():
    with pytest.raises(ValueError,match='exceeds'):
        list(module.batches([{'readme':'x'*200}],max_bytes=100))
