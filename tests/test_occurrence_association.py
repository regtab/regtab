import pytest

from regtab import (
    AtpMatcher,
    RtlCompiler,
    SchemaConstructionStrategy,
    TableInterpreter,
    TableSyntax,
)


STRATEGIES = [
    SchemaConstructionStrategy.RECORD_FIRST,
    SchemaConstructionStrategy.POSITION_FIRST,
]


def extract(rtl, rows, *, strategy=SchemaConstructionStrategy.RECORD_FIRST, threads=1, missing=None, template=None):
    table = TableSyntax.from_rows(rows)
    pattern = RtlCompiler.compile(rtl)
    itm = AtpMatcher.match(pattern, table)
    assert itm is not None
    interpreter = TableInterpreter().with_strategy(strategy).with_num_threads(threads)
    if missing is not None:
        interpreter = interpreter.with_missing_value_handler(missing)
    if template is not None:
        interpreter = interpreter.with_anonymous_attribute_template(template)
    rs = interpreter.interpret(itm)
    return rs.schema.attributes, [[record.get(attribute) for attribute in rs.schema.attributes] for record in rs.records]


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("threads", [1, 4])
def test_reused_live_anchor_keeps_occurrence_values(strategy, threads):
    assert extract("[ [VAL: ()->REC] [VAL: LT->REC] ]", [["A", "B"]], strategy=strategy, threads=threads) == (
        ["$a_1", "$a_2"],
        [["A", None], ["B", "A"]],
    )


@pytest.mark.parametrize("strategy", STRATEGIES)
@pytest.mark.parametrize("threads", [1, 4])
def test_reused_anonymous_item_at_different_positions(strategy, threads):
    assert extract(
        "[ [VAL: 'X'->REC] [VAL: ('X','X')->REC] ]",
        [["A", "B"]],
        strategy=strategy,
        threads=threads,
    ) == (
        ["$a_1", "$a_2", "$a_3"],
        [["A", "X", None], ["B", "X", "X"]],
    )


def test_anonymous_anchor_record_preserves_named_live_anchor_occurrence():
    assert extract("[ [VAL: 'ND'->AVP, ()->REC] [VAL: LT->REC] ]", [["A", "B"]]) == (
        ["ND", "$a_1"],
        [["A", None], ["A", "B"]],
    )


def test_same_anonymous_item_at_same_position_preserves_duplicate_records():
    assert extract("[ [VAL: 'X'->REC] ]+", [["A"], ["A"]]) == (
        ["$a_1", "$a_2"],
        [["A", "X"], ["A", "X"]],
    )


def test_occurrence_fresh_names_collision_and_custom_template():
    rtl = "[ [VAL: 'X'->REC] [ATTR] ]"
    assert extract(rtl, [["A", "$a_1"]]) == (["$a_2", "$a_3"], [["A", "X"]])
    assert extract(rtl, [["A", "A1"]], template="A%i") == (["A2", "A3"], [["A", "X"]])


def test_occurrence_missing_handler_and_empty_state():
    assert extract(
        "[ [VAL: ()->REC] [VAL: LT->REC] ]",
        [["A", "B"]],
        missing=lambda attribute: f"<{attribute}>",
    ) == (["$a_1", "$a_2"], [["A", "<$a_2>"], ["B", "A"]])
    assert extract("[ [VAL] ]", [["A"]]) == (["$a_1"], [])


def test_occurrence_plan_preserves_worked_example():
    rtl = """
        [ [] [VAL: 'AIRLINE'->AVP]+ ]
        [ [VAL: 'AIRPORT'->AVP]
          [VAL: (COL, ROW, CL)->REC, 'ND'->AVP " " VAL: 'MON'->AVP]+ ]+
    """
    rows = [
        ["", "CA", "HU"],
        ["IKT", "0 Jan", "8 Feb"],
        ["SVO", "31 Jan", "40 Feb"],
    ]
    assert extract(rtl, rows) == (
        ["ND", "AIRLINE", "AIRPORT", "MON"],
        [
            ["0", "CA", "IKT", "Jan"],
            ["8", "HU", "IKT", "Feb"],
            ["31", "CA", "SVO", "Jan"],
            ["40", "HU", "SVO", "Feb"],
        ],
    )
