import logging
import os
import shutil
import subprocess
import tempfile
import time

# Setup logger
logger = logging.getLogger(__name__)


def evaluate_code_with_subprocess(
    code: str, input_data: str, expected_output: str
) -> bool:
    # Use project directory for temporary files instead of /tmp
    project_temp_dir = os.path.join(os.path.dirname(__file__), "..", "temp_eval")
    os.makedirs(project_temp_dir, exist_ok=True)

    # Clean up old temporary directories (older than 1 hour) to prevent accumulation
    try:
        current_time = time.time()
        for item in os.listdir(project_temp_dir):
            item_path = os.path.join(project_temp_dir, item)
            if os.path.isdir(item_path) and item.startswith("tmp"):
                # Check if directory is older than 1 hour
                if current_time - os.path.getctime(item_path) > 3600:
                    shutil.rmtree(item_path, ignore_errors=True)
    except Exception:
        # Ignore cleanup errors, continue with main operation
        pass

    with tempfile.TemporaryDirectory(dir=project_temp_dir) as temp_dir:
        # Write code to temporary file
        code_file = os.path.join(temp_dir, "code.py")
        with open(code_file, "w", encoding="utf-8") as f:
            f.write(code)

        # Generate unique container name
        import uuid

        container_name = f"eval_{uuid.uuid4().hex[:16]}"

        try:
            # Build Docker command with increased timeout and memory limits
            docker_cmd = [
                "docker",
                "run",
                "--rm",
                "-i",
                "--name",
                container_name,
                "--memory=256m",
                "--cpus=1.0",
                "--network=none",  # Disable network access for security
                "-v",
                f"{temp_dir}:/app",
                "-w",
                "/app",
                "python:3.9-slim",
                "python",
                "-u",
                "code.py",
            ]

            # Execute with input
            process = subprocess.Popen(
                docker_cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )

            # Send input and get output with longer timeout
            try:
                stdout, stderr = process.communicate(input=input_data, timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    stdout, stderr = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    stdout, stderr = "", "Process terminated due to timeout"
                logger.error("Code execution timed out")
                return False

            # Check if execution was successful
            if process.returncode != 0:
                logger.error(
                    f"Code execution failed with return code {process.returncode}"
                )
                if stderr:
                    logger.error(f"Error output: {stderr}")
                logger.error(f"Input data: {input_data!r}")
                logger.error(f"Expected output: {expected_output!r}")
                # Log full code when execution fails, not just a snippet
                logger.error(f"Failed code:\n{code}")
                return False

            # Compare output with expected output
            actual_output = stdout.strip()
            expected_output_clean = expected_output.strip()

            # Log test case information if output doesn't match
            if actual_output != expected_output_clean:
                logger.error("Test case failed - output mismatch")
                logger.error(f"Expected output: {expected_output_clean!r}")
                logger.error(f"Actual output: {actual_output!r}")
                logger.error(f"Input data: {input_data!r}")
                logger.error(f"Code snippet: {code!r}")

                # Show character-by-character comparison for debugging
                if len(expected_output_clean) != len(actual_output):
                    logger.error(
                        f"Length mismatch - Expected: {len(expected_output_clean)}, Actual: {len(actual_output)}"
                    )

                # Find first differing character
                for i, (exp_char, act_char) in enumerate(
                    zip(expected_output_clean, actual_output)
                ):
                    if exp_char != act_char:
                        logger.debug(
                            f"First difference at position {i}: expected '{exp_char}' (ord {ord(exp_char)}), got '{act_char}' (ord {ord(act_char)})"
                        )
                        break

            return actual_output == expected_output_clean

        except Exception as e:
            logger.error(f"Subprocess Docker execution failed: {e!s}")
            logger.error(f"Input data: {input_data!r}")
            logger.error(f"Expected output: {expected_output!r}")
            # Log full code when subprocess fails
            logger.error(f"Failed code:\n{code}")
            return False
        finally:
            # Ensure container is cleaned up in case of any unexpected errors
            try:
                subprocess.run(
                    ["docker", "stop", container_name],
                    check=False,
                    capture_output=True,
                    timeout=10,
                )
            except Exception:
                pass  # Container may already be stopped, ignore errors


def eval_local(code: str, input_data: str, expected_output: str) -> bool:
    # Use project directory for temporary files
    project_temp_dir = os.path.join(os.path.dirname(__file__), "..", "temp_eval")
    os.makedirs(project_temp_dir, exist_ok=True)

    # Clean up old temporary directories
    try:
        current_time = time.time()
        for item in os.listdir(project_temp_dir):
            item_path = os.path.join(project_temp_dir, item)
            if os.path.isdir(item_path) and item.startswith("tmp"):
                if current_time - os.path.getctime(item_path) > 3600:
                    shutil.rmtree(item_path, ignore_errors=True)
    except Exception:
        pass

    with tempfile.TemporaryDirectory(dir=project_temp_dir) as temp_dir:
        # Write code to temporary file
        code_file = os.path.join(temp_dir, "code.py")
        with open(code_file, "w", encoding="utf-8") as f:
            f.write(code)

        try:
            # Execute Python directly (no Docker)
            python_cmd = ["python", "-u", code_file]

            # Execute with input
            process = subprocess.Popen(
                python_cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=temp_dir,
            )

            # Send input and get output
            try:
                stdout, stderr = process.communicate(input=input_data, timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    stdout, stderr = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    stdout, stderr = "", "Process terminated due to timeout"
                logger.error("Code execution timed out")
                logger.debug(f"Input data: {input_data!r}")
                logger.debug(f"Expected output: {expected_output!r}")
                return False

            # Check if execution was successful
            if process.returncode != 0:
                logger.error(
                    f"Code execution failed with return code {process.returncode}"
                )
                if stderr:
                    logger.error(f"Error output: {stderr}")
                logger.error(f"Input data: {input_data!r}")
                logger.error(f"Expected output: {expected_output!r}")
                logger.error(f"Failed code:\n{code}")
                return False

            # Compare output with expected output
            actual_output = stdout.strip()
            expected_output_clean = expected_output.strip()

            # Log test case information if output doesn't match
            if actual_output != expected_output_clean:
                logger.error("Test case failed - output mismatch")
                logger.error(f"Expected output: {expected_output_clean!r}")
                logger.error(f"Actual output: {actual_output!r}")
                logger.error(f"Input data: {input_data!r}")
                logger.error(f"Code snippet: {code!r}")

                # Show character-by-character comparison for debugging
                if len(expected_output_clean) != len(actual_output):
                    logger.error(
                        f"Length mismatch - Expected: {len(expected_output_clean)}, Actual: {len(actual_output)}"
                    )

                # Find first differing character
                for i, (exp_char, act_char) in enumerate(
                    zip(expected_output_clean, actual_output)
                ):
                    if exp_char != act_char:
                        logger.debug(
                            f"First difference at position {i}: expected '{exp_char}' (ord {ord(exp_char)}), got '{act_char}' (ord {ord(act_char)})"
                        )
                        break

            return actual_output == expected_output_clean

        except Exception as e:
            logger.error(f"Local subprocess execution failed: {e!s}")
            logger.error(f"Input data: {input_data!r}")
            logger.error(f"Expected output: {expected_output!r}")
            logger.error(f"Failed code:\n{code}")
            return False


# Main evaluation function
def safe_eval(
    code: str, input_data: str, expected_output: str, safe_flag: bool = True
) -> bool:
    if safe_flag:
        return evaluate_code_with_subprocess(code, input_data, expected_output)

    return eval_local(code, input_data, expected_output)
