"""Porter stemmer: the algorithm's published reference pairs, plus the pairs this project depends on."""

import pytest
from m6.embed import raw_words, tokens
from m6.stem import stem

PAIRS = (
    "caresses caress ponies poni ties ti caress caress cats cat feed feed agreed agre plastered plaster bled bled motoring motor sing sing "
    "conflated conflat troubled troubl sized size hopping hop tanned tan falling fall hissing hiss fizzed fizz failing fail filing file "
    "happy happi sky sky relational relat conditional condit rational ration digitizer digit conformabli conform radicalli radic "
    "differentli differ vileli vile analogousli analog vietnamization vietnam predication predic operator oper feudalism feudal "
    "decisiveness decis hopefulness hope callousness callous formaliti formal sensitiviti sensit sensibiliti sensibl triplicate triplic "
    "formative form formalize formal electriciti electr electrical electr hopeful hope goodness good revival reviv allowance allow "
    "inference infer airliner airlin gyroscopic gyroscop adjustable adjust defensible defens irritant irrit replacement replac "
    "adjustment adjust dependent depend adoption adopt homologou homolog communism commun activate activ angulariti angular "
    "homologous homolog effective effect bowdlerize bowdler probate probat rate rate cease ceas controll control roll roll"
).split()


@pytest.mark.parametrize(("word", "expected"), list(zip(PAIRS[::2], PAIRS[1::2])))
def test_porter_reference_pairs(word: str, expected: str) -> None:
    assert stem(word) == expected


def test_automate_and_automation_meet() -> None:
    assert stem("automate") == stem("automation") and stem("workflows") == stem("workflow")
    assert set(tokens("automate workflows")) == set(tokens("workflow automation"))


def test_short_and_non_alpha_words_are_left_alone() -> None:
    assert stem("is") == "is" and stem("n8n") == "n8n" and stem("k8s") == "k8s" and stem("2026") == "2026"


def test_raw_words_keep_everything_for_postgres() -> None:
    assert raw_words("The Flashcards, n8n!") == ["the", "flashcards", "n8n"]
