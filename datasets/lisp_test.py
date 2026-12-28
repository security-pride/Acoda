from lisp import main


def esegui(monkeypatch, *righe):
    ingresso = iter([*righe, ""])  # la riga vuota chiude l'input
    monkeypatch.setattr("builtins.input", lambda *args: next(ingresso))
    return main()


def test_aritmetica_annidata(monkeypatch):
    assert esegui(monkeypatch, "(+ (* 3 4) (- 10 5))") == 17


def test_fattoriale_ricorsivo(monkeypatch):
    assert (
        esegui(
            monkeypatch,
            "(define fact (lambda (n)",
            "  (if (< n 2) 1 (* n (fact (- n 1))))))",
            "(fact 10)",
        )
        == 3628800
    )


def test_closure(monkeypatch):
    assert (
        esegui(
            monkeypatch,
            "(define make-adder (lambda (n) (lambda (x) (+ x n))))",
            "(define add5 (make-adder 5))",
            "(add5 37)",
        )
        == 42
    )
