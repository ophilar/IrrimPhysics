from pathlib import Path
import pytest
from defusedxml import ElementTree
from defusedxml.common import DTDForbidden
from irrimphysics.provenance import verify_vendor_checkout


def test_unrecorded_vendor_is_rejected(tmp_path):
    path = tmp_path / "vendor" / "rows"
    path.mkdir(parents=True)
    with pytest.raises(ValueError, match="recorded vendor"):
        verify_vendor_checkout(path, "rows")


def test_regression_xml_disallows_dtd(tmp_path):
    report = tmp_path / "report.xml"
    report.write_text('<!DOCTYPE testsuite [<!ENTITY x "data">]><testsuite>&x;</testsuite>')
    with pytest.raises(DTDForbidden):
        ElementTree.parse(report, forbid_dtd=True)
