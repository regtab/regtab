"""ANCH(n) / REC(n) at the RTL level: the settings prefix, inline REC(n) on an
atomic content specification and inline REC(n) inside a delimited one request the
same transformation, and it moves the anchor *attribute* -- name together with its
values (port of jRegTab's RtlAnchorPositionFormsTest)."""

import pytest

from regtab import (
    AtpMatcher,
    RtlCompileError,
    RtlCompiler,
    SchemaConstructionStrategy,
    TableInterpreter,
    TableSyntax,
)

# Header row + two data rows; the anchor column ("Lokaler") sits in the middle.
TABLE = [
    ["Dato", "Lokaler", "Klasse"],
    ["20.05", "AU", "0"],
    ["11.06", "A2.1", "1"],
]

SETTINGS_PREFIX = """\
<ANCH(1)>
[ [ATTR]+ ]
[ COL->AVP [VAL] [VAL: ROW*->REC] [VAL] ]+
"""

INLINE_ATOMIC = """\
[ [ATTR]+ ]
[ COL->AVP [VAL] [VAL: ROW*->REC(1)] [VAL] ]+
"""

INLINE_DELIMITED = """\
[ [ATTR]+ ]
[ COL->AVP [VAL] [(VAL: ROW*->REC(1)){','}] [VAL] ]+
"""


def make_table(rows):
    t = TableSyntax(len(rows), len(rows[0]))
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            t.cell(r, c).set_text(v)
    return t


def run_pattern(pattern, rows):
    itm = AtpMatcher.match(pattern, make_table(rows))
    assert itm is not None, f"pattern did not match:\n{pattern}"
    return pattern.transform(
        TableInterpreter()
        .with_strategy(SchemaConstructionStrategy.RECORD_FIRST)
        .interpret(itm)
    )


def run(rtl, rows):
    return run_pattern(RtlCompiler.compile(rtl), rows)


def values(rs, record):
    return [rs[record][a] for a in rs.schema.attributes]


def dump(rs):
    return "\n".join(
        [str(rs.schema.attributes)] + [str(values(rs, i)) for i in range(len(rs))]
    )


def test_settings_prefix_moves_the_anchor_attribute():
    # The extracted schema is anchor-first (Lokaler, Dato, Klasse); ANCH(1) restores
    # the column order of the table with every attribute-value binding intact.
    rs = run(SETTINGS_PREFIX, TABLE)
    assert rs.schema.attributes == ["Dato", "Lokaler", "Klasse"]
    assert values(rs, 0) == ["20.05", "AU", "0"]
    assert values(rs, 1) == ["11.06", "A2.1", "1"]


def test_all_three_forms_agree():
    via_settings = run(SETTINGS_PREFIX, TABLE)
    via_atomic = run(INLINE_ATOMIC, TABLE)
    via_delimited = run(INLINE_DELIMITED, TABLE)
    assert dump(via_settings) == dump(via_atomic)
    assert dump(via_settings) == dump(via_delimited)


def test_inline_rec_inside_delimited_specification():
    # One record per token, names intact; tokens are raw, so " C1.1" keeps its
    # leading space (the S_delim rule).
    rows = [
        ["Dato", "Lokaler", "Klasse"],
        ["20.05", "AU, C1.1", "0"],
        ["11.06", "A2.1", "1"],
    ]
    rs = run(INLINE_DELIMITED, rows)
    assert rs.schema.attributes == ["Dato", "Lokaler", "Klasse"]
    assert len(rs) == 3
    assert values(rs, 0) == ["20.05", "AU", "0"]
    assert values(rs, 1) == ["20.05", " C1.1", "0"]
    assert values(rs, 2) == ["11.06", "A2.1", "1"]


def test_aux_local_actions_rejected():
    for action in ("()->REC", "ST->FILL"):
        with pytest.raises(RtlCompileError, match="AUX does not allow local action specifications"):
            RtlCompiler.compile(f"[ [AUX: {action}] ]")


def test_aux_local_action_rejected_by_public_api():
    from regtab import (
        ActionSpec,
        AtomicContentSpec,
        CellPattern,
        RowPattern,
        SubtablePattern,
        TablePattern,
    )

    with pytest.raises(RuntimeError, match="AUX does not allow local action specifications"):
        TablePattern.of(
            SubtablePattern.of(
                RowPattern.of(CellPattern.of(AtomicContentSpec.aux(ActionSpec.rec())))
            )
        )


def test_aux_inherited_actions_are_skipped():
    pattern = RtlCompiler.compile("[ 'X'->AVP [AUX] ]")
    itm = AtpMatcher.match(pattern, TableSyntax.from_rows([["aux"]]))
    assert itm is not None
    assert itm.semantics.action_count() == 0
    assert len(TableInterpreter().interpret(itm)) == 0


def test_attribute_anchor_accepts_context_attribute_for_string_ops():
    cases = [
        ("'X'->FILL", "X"),
        ("'Pre'->PREFIX(', ')", "Pre, OLD"),
        ("'Post'->SUFFIX(', ')", "OLD, Post"),
    ]
    for action, expected_attribute in cases:
        rs = run(
            f"[ [ATTR: {action}] [VAL: SR->AVP, ()->REC] ]",
            [["OLD", "42"]],
        )
        assert rs.schema.attributes == [expected_attribute]
        assert rs[0][expected_attribute] == "42"


def test_attribute_anchor_accepts_value_providers_for_string_ops():
    from regtab import (
        ActionSpec,
        AtomicContentSpec,
        CellPattern,
        ItemFilterConditionSpec,
        ProviderSpec,
        RowPattern,
        SubtablePattern,
        TablePattern,
    )

    all_items = ItemFilterConditionSpec.custom("all", lambda _anchor, _candidate: True)
    for provider in (ProviderSpec.ctx_val("X"), ProviderSpec.val(all_items)):
        pattern = TablePattern.of(
            SubtablePattern.of(
                RowPattern.of(
                    CellPattern.of(AtomicContentSpec.attr(ActionSpec.fill("", provider))),
                    CellPattern.of(AtomicContentSpec.val()),
                    CellPattern.of(
                        AtomicContentSpec.val(
                            ActionSpec.avp(ProviderSpec.attr(all_items)),
                            ActionSpec.rec(),
                        )
                    ),
                )
            )
        )
        rs = run_pattern(pattern, [["OLD", "X", "42"]])
        assert rs.schema.attributes == ["X"]
        assert rs[0]["X"] == "42"


def test_avp_rejects_multiple_context_attributes_but_fill_accepts_them():
    with pytest.raises(RtlCompileError, match="at most one context attribute provider"):
        RtlCompiler.compile("[ [VAL: ('A','B')->AVP] ]")

    rs = run(
        "[ [ATTR: ('A','B')->FILL(', ')] [VAL: SR->AVP, ()->REC] ]",
        [["OLD", "42"]],
    )
    assert rs.schema.attributes == ["A, B"]
    assert rs[0]["A, B"] == "42"


def test_inherited_string_action_applies_to_attribute_anchor():
    rs = run(
        "[ {'X'->FILL [ATTR]} [VAL: ROW->AVP, ()->REC] ]",
        [["OLD", "42"]],
    )
    assert rs.schema.attributes == ["X"]
    assert rs[0]["X"] == "42"


def test_non_string_actions_on_attribute_anchor_remain_noop():
    for action in ("COL->AVP", "COL->REC", "COL->CONCAT", "COL->JOIN"):
        rs = run(
            f"[ [ATTR: {action}] ]\n[ [VAL: ()->REC] ]",
            [["OLD"], ["42"]],
        )
        assert rs.schema.attributes == ["$a_1"]
        assert rs[0]["$a_1"] == "42"


def split_input():
    from regtab import Recordset, Schema

    return Recordset(
        Schema(["X", "Y"]),
        [
            {"X": "a/b", "Y": "p"},
            {"X": "c", "Y": "q/r/s"},
            {"X": None, "Y": None},
            {"X": "", "Y": "t"},
        ],
    )


def test_delimited_field_split_semantics():
    from regtab import DelimitedFieldSplit

    rs = DelimitedFieldSplit("/").apply(split_input())
    assert rs.schema.attributes == ["$a_1", "$a_2", "$a_3", "$a_4", "$a_5"]
    assert [[record[a] for a in rs.schema.attributes] for record in rs.records] == [
        ["a", "b", "p", "", ""],
        ["c", "", "q", "r", "s"],
        ["", "", "", "", ""],
        ["", "", "t", "", ""],
    ]


def test_delimited_field_split_selection_and_noop():
    from regtab import DelimitedFieldSplit, Recordset, Schema

    rs = DelimitedFieldSplit("/", only_attributes={"X"}).apply(split_input())
    assert rs.schema.attributes == ["$a_1", "$a_2", "$a_3"]
    assert [[record[a] for a in rs.schema.attributes] for record in rs.records] == [
        ["a", "b", "p"],
        ["c", "", "q/r/s"],
        ["", "", ""],
        ["", "", "t"],
    ]

    unchanged = Recordset(Schema(["X"]), [{"X": None}])
    out = DelimitedFieldSplit("/").apply(unchanged)
    assert out.schema.attributes == ["X"] and out[0]["X"] is None
