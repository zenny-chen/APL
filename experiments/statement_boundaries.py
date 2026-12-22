"""Model one AL boundary at a time. Run with Python 3.8+.

The caller supplies the grammatical role at the boundary, as a parser would.
This scanner handles only the tokens in the examples. The model tests where
an item ends, not the validity or type of the entire program.
"""
import re
import unittest
from typing import NamedTuple


class Token(NamedTuple):
    text: str
    start: int
    end: int
    newline: bool


# Longest spelling first. A generic closer is a single '>'.
OPERATORS = (
    "== != < > <= >= + - * / % ! ~ & | ^ && || </ /> ?? ..< ..= "
    "= += -= *= /= %= &= |= ^= </= />= -> =>"
).split()
SPELLINGS = sorted(OPERATORS, key=len, reverse=True)
TOKEN = re.compile(r'"(?:\\.|[^"\\\n])*"|[a-zA-Z_0-9]+|'
                   + "|".join(map(re.escape, SPELLINGS)) + r"|[()\[\]{},.:;?@]")


def scan(source):
    """Track trivia breaks and adjacency. Offsets here are Python string indices."""
    i = depth = 0
    tokens = []
    while i < len(source):
        if source.startswith("#$", i):
            depth += 1
            i += 2
        elif depth and source.startswith("$#", i):
            depth -= 1
            i += 2
        elif depth or source[i] in " \t\r\n":
            i += 1
        elif source[i] == "#":
            end = source.find("\n", i)
            i = len(source) if end < 0 else end
        else:
            match = TOKEN.match(source, i)
            if not match:
                raise ValueError("outside the example token subset")
            prev = tokens[-1].end if tokens else 0
            tokens.append(Token(match[0], i, match.end(), "\n" in source[prev:i]))
            i = match.end()
    if depth:
        raise ValueError("unterminated block comment")
    return tokens


def boundary(left, right, role):
    """One local decision. The caller still checks which tokens are legal next."""
    if left is None or role == "empty":
        return "error" if right and right.text == ";" else "empty"
    if role == "attribute-name" and (right is None or left.end != right.start):
        return "error"
    if role == "list":
        # The list production checks closers, commas and header separators.
        return "list"
    if right and right.text == ";" and right.newline:
        return "error"  # No standalone separator on the next line.
    if right is None or right.text in {";", "}"}:
        if role in {"required", "attribute-name", "do-tail"}:
            return "error"
        return "end"
    if role == "do-tail":
        return "continue" if right.text == "while" else "error"
    if role == "if-tail" and right.text == "else":
        return "continue"
    if role in {"if-tail", "block-statement"}:
        return "end"
    if role == "required" or not right.newline:
        return "continue"
    if role == "receiver" and right.text == ".":
        return "continue"
    return "end"


class BoundaryTests(unittest.TestCase):
    def at(self, source, index, role, expected):
        tokens = scan(source)
        self.assertLessEqual(index, len(tokens), source)
        left = tokens[index - 1] if index else None
        right = tokens[index] if index < len(tokens) else None
        self.assertEqual(boundary(left, right, role), expected, source)

    def test_longest_match(self):
        for op in OPERATORS:
            self.assertEqual([t.text for t in scan("a" + op + "b")], ["a", op, "b"])
        for src, expected in [
            ("T<U<V>>", ["T", "<", "U", "<", "V", ">", ">"]),
            ("Value<a>=b", ["Value", "<", "a", ">=", "b"]),
            ("a<\n/b", ["a", "<", "/", "b"]),
            ("a<#$$#/b", ["a", "<", "/", "b"]),
        ]:
            self.assertEqual([t.text for t in scan(src)], expected)

    def test_comment_boundaries(self):
        for br in ("\n", "\r\n"):
            for gap in (br, "# note" + br, "#$ #$" + br + "$# $#", br + br):
                self.at("x" + gap + "y", 1, "receiver", "end")
                self.at("x +" + gap + "y", 2, "required", "continue")
        self.assertFalse(scan("x#$$#y")[1].newline)
        self.assertEqual(len(scan('"#$" # comment')), 1)
        with self.assertRaises(ValueError):
            scan("#$ outer #$ inner $#")

    def test_attribute_name(self):
        self.at("@range(x)", 1, "attribute-name", "continue")
        for gap in (" ", "\n", "#$$#"):
            self.at("@" + gap + "range(x)", 1, "attribute-name", "error")
        self.at("@range(x)\nvar v", 5, "required", "continue")

    def test_operator_and_generic_roles(self):
        self.at("a >\nb", 2, "required", "continue")
        self.at("type T = Pair<u8>\nlet x", 7, "complete", "end")
        self.at("a\n- b", 1, "receiver", "end")
        self.at("a -\nb", 2, "required", "continue")
        self.at("(a\n- b)", 2, "list", "list")
        self.at("a +\n}", 2, "required", "error")
        self.at("let n =", 3, "required", "error")
        self.at("type T = u32?\nlet b", 5, "complete", "end")
        self.at("let v: i32?\n= none", 5, "required", "continue")

    def test_receiver_and_tuple(self):
        self.at("data\n.load()", 1, "receiver", "continue")
        self.at("data.\nload()", 2, "required", "continue")
        for token in ("(", "[", "..<", "..=", "??", "+", "=", "&&"):
            self.at("x\n" + token, 1, "receiver", "end")
        self.at("let ty = y /> 4u32\n(tx, ty)", 6, "receiver", "end")

    def test_nested_block(self):
        source = "map(data,\nfn(x) { let y = x\n y + 1 }\n)"
        self.at(source, 4, "list", "list")
        self.at(source, 13, "receiver", "end")
        self.at(source, 17, "list", "list")

    def test_control_transfers(self):
        self.at("return\ncalculate()", 1, "bare-transfer", "end")
        self.at("return (\na + b)", 2, "list", "list")
        self.at("return data\n.load()", 2, "receiver", "continue")
        self.at("return #$\n$# data", 1, "bare-transfer", "end")
        for keyword in ("break", "continue"):
            self.at(keyword + '\n@label("outer")', 1, "bare-transfer", "end")
            self.at(keyword + ' @label("outer")', 1, "bare-transfer", "continue")

    def test_owner_of_a_closing_brace(self):
        self.at("}\nelse", 1, "if-tail", "continue")
        self.at("}\nwhile", 1, "do-tail", "continue")
        self.at("}\nwhile", 1, "complete", "end")
        self.at("}; while", 1, "do-tail", "error")
        self.at("} if (b)", 1, "if-tail", "end")
        self.at("} * 3i32", 1, "receiver", "continue")

    def test_separators(self):
        self.at(";", 0, "empty", "error")
        self.at("x;;", 2, "empty", "error")
        self.at("x\n;", 1, "receiver", "error")
        self.at("i = 0\n; i < n", 3, "list", "list")
        self.at("}", 0, "empty", "empty")
        self.at("42i32; }", 1, "receiver", "end")
        self.at("42i32 }", 1, "receiver", "end")
        self.at("42i32", 1, "receiver", "end")
        self.at("while (pending());", 6, "required", "error")
        self.at("if (let ok = ready(); ok)", 8, "list", "list")


if __name__ == "__main__":
    unittest.main()
