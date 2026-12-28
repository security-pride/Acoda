import logging

from llm import call_llm

from .utils import extract_code_from_response

logger = logging.getLogger(__name__)


def deobfuscate_code(
    code, is_local=True, model_name="deepseek-coder:6.7B", lang="Python"
):
    # Create the prompt for deobfuscation
    prompt = f"""

Please help me deobfuscate the following {lang} code. There are two rules to follow:

1. If you think the code is already clear, you can return it without any changes, without any additional explanations or comments.
2. Only return the code in the specified format, without any additional explanations or comments.

Original obfuscated code:
```
{code}
```

Don't include any explanations or comments or other metadata, just return the code in the following format:
```
***Deobfuscated Code***
[Your returned code]
```

For example:
Original obfuscated code:
```
def calculate_square_plus_two(x):
    result = x + 2
    return x*x
```
Then you need to return the deobfuscated code in the following format:
```
***Deobfuscated Code***
def f(x):
    return x * 2
```

If the code is already clear, you can return it without any changes, like this:
```
***Deobfuscated Code***
def calculate_square_plus_two(x):
    result = x + 2
    return x*x
```

"""

    role_prompt = f"You are a code deobfuscation expert. You help analyze and deobfuscate {lang} code to make it more readable and understandable."

    response = call_llm(
        prompt, lang, role_prompt, model_name=model_name, is_local=is_local
    )

    # Extract the deobfuscated code from the response
    deobfuscated_code = extract_code_from_response(response)

    return deobfuscated_code
