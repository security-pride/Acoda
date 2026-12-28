import operator as op
import sys

OPS = {"+": op.add, "-": op.sub, "*": op.mul, "<": op.lt, "=": op.eq}


def parse(tokens):
    t = tokens.pop(0)
    if t == "(":
        node = []
        while tokens[0] != ")":
            node.append(parse(tokens))
        tokens.pop(0)  # scarta ")"
        return node
    return int(t) if t.lstrip("-").isdigit() else t


def ev(x, env):
    if isinstance(x, str):
        return env[x]  # variabile
    if isinstance(x, int):
        return x  # numero
    head, *args = x
    if head == "if":
        return ev(args[1] if ev(args[0], env) else args[2], env)
    if head == "define":
        env[args[0]] = ev(args[1], env)
        return None
    if head == "lambda":
        return lambda *vals: ev(args[1], env | dict(zip(args[0], vals)))
    return ev(head, env)(*[ev(a, env) for a in args])


def run(source):
    tokens = source.replace("(", " ( ").replace(")", " ) ").split()
    env, result = dict(OPS), None
    while tokens:
        result = ev(parse(tokens), env)
    return result


def main():
    for line in sys.stdin:
        if not line.strip():
            continue  # ignora le righe vuote
        try:
            print(run(line), flush=True)
        except Exception as e:
            print(f"Errore: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
