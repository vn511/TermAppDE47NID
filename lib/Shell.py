import subprocess
import sys


class Shell:
    """Utility wrapper for running shell/subprocess commands."""

    def run(self, command, check=True):
        """Run *command* via the system shell.

        Prints the command before executing it.  When *check* is ``True``
        (the default) a :class:`subprocess.CalledProcessError` is raised if
        the process exits with a non-zero return code.
        """
        print("+ {}".format(command))
        sys.stdout.flush()
        result = subprocess.run(command, shell=True, check=False)
        if check and result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, command)
        return result

    def execute(self, command):
        """Alias for :meth:`run`."""
        return self.run(command)
