import operator as op
import sys

OPS = {
    "+": op.add,
    "-": op.sub,
    "*": op.mul,
    "<": op.lt,
    "=": op.eq,
}


def parse_tokens(tokens):
    token = tokens.pop(0)
    if token == "(":
        node = []
        while tokens[0] != ")":
            node.append(parse_tokens(tokens))
        tokens.pop(0)
        return node
    return int(token) if token.lstrip("-").isdigit() else token


def evaluate(expr, env):
    if isinstance(expr, str):
        return env[expr]
    if isinstance(expr, int):
        return expr

    head, *args = expr

    if head == "if":
        return evaluate(args[1] if evaluate(args[0], env) else args[2], env)

    if head == "define":
        env[args[0]] = evaluate(args[1], env)
        return None

    if head == "lambda":
        return lambda *values: evaluate(
            args[1], env | dict(zip(args[0], values))
        )

    return evaluate(head, env)(*[evaluate(arg, env) for arg in args])


def interpret(source):
    tokens = source.replace("(", " (").replace(")", " )").split()
    env = dict(OPS)
    result = None

    while tokens:
        result = evaluate(parse_tokens(tokens), env)

    return result


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            print(interpret(line), flush=True)
        except Exception as e:
            print(f"Errore: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
