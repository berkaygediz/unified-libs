# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Document error hierarchy tests."""

from __future__ import annotations

from unified_libs.msdoc.errors import DocError, EncryptedDocError


def test_encrypted_error_is_a_doc_error() -> None:
    error = EncryptedDocError("password")
    assert isinstance(error, DocError)
    assert isinstance(error, Exception)
    assert str(error) == "password"


def test_doc_error_is_distinct_from_cfb_error() -> None:
    from unified_libs.cfb import CfbError

    assert not issubclass(DocError, CfbError)
    assert not issubclass(CfbError, DocError)
