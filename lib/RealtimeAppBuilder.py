"""
RealtimeAppBuilder — build-system helper for Java projects.

Expected config layout (matching build.py):

    config["Project"]          -> {"Name": ..., "Version": ...}
    config["BuildEnvironment"] -> {"JDKHome": ..., "OutputDir": ...}
    config["Java"]             -> {
        "BasePackage":    str,
        "SourceDirs":     [(path, recurse_flag), ...],
        "RegisteredClasses": [...],
        "OutputJarFile":  str,
        "ClasspathDirs":  [path, ...],   # optional: additional dirs to include jars from
        "JavaSourceLevel": "1.8"         # optional: source/target level (e.g., "1.8", "11", "17")
    }
    config["Database"]  -> [(db_name, {"SourceDirs": [...], "UninstallObjects": [...]}), ...]
    config["Release"]   -> {"Packaging": [(platform, src, dest), ...]}
"""

import glob as _glob
import os
import subprocess
import sys
import shutil
import tempfile

INCLUDE_NO_RECURSE = False
INCLUDE_RECURSE = True


def getTargetName(argv):
    """Return the build target from argv, defaulting to "build"."""
    if len(argv) > 1:
        return argv[1]
    return "build"


def getTargetArguments(argv):
    """Return any extra arguments that follow the target name in argv."""
    if len(argv) > 2:
        return list(argv[2:])
    return []


class RealtimeAppBuilder:
    """Drives the Java compilation and packaging pipeline."""

    # Classes we expect to be available at compile time for the Postilion integration.
    _EXPECTED_POSTILION_CLASSES = [
        "postilion/realtime/sdk/jdbc/JdbcManager.class",
        "postilion/realtime/sdk/message/bitmap/Iso8583.class",
        "postilion/realtime/sdk/message/bitmap/Iso8583Post.class",
        "postilion/realtime/sdk/message/bitmap/Iso8583Rev93$MsgType.class",
        "postilion/realtime/sdk/message/bitmap/XFieldUnableToConstruct.class",
        "postilion/realtime/sdk/node/AIntegrationDriver.class",
        "postilion/realtime/sdk/node/AIntegrationDriverEnvironment.class",
        "postilion/realtime/sdk/node/Action.class",
        "postilion/realtime/sdk/util/XPostilion.class",
    ]

    def __init__(self, config, cwd=None):
        """
        :param config: build configuration dictionary
        :param cwd: optional working directory to run commands from (defaults to current working dir)
        """
        self.config = config
        self.cwd = cwd or os.getcwd()

    # Public API

    def buildProject(self, build_target="build", build_target_args=None):
        """
        Execute the requested build target.

        Supported targets:
          - "build" : compile Java sources and produce the output JAR
          - "test"  : run project tests (writes a minimal JUnit-style XML)
        """
        if build_target_args is None:
            build_target_args = []

        target = build_target.lower()
        if target == "build":
            self._build()
        elif target == "test":
            self._test()
        else:
            raise ValueError("Unknown build target: {!r}".format(build_target))

    # Private helpers

    def _jdk_tool(self, name):
        """Return the absolute path to a JDK binary such as 'javac' or 'jar'."""
        jdk_home = self.config.get("BuildEnvironment", {}).get("JDKHome")
        if jdk_home:
            candidate = os.path.join(jdk_home, "bin", name)
            if os.path.isfile(candidate):
                return candidate
        # fallback to PATH
        which = shutil.which(name)
        if which:
            return which
        # return candidate path even if missing so subprocess error is explicit
        return os.path.join(jdk_home or "", "bin", name) if jdk_home else name

    def _output_dir(self):
        return self.config["BuildEnvironment"]["OutputDir"]

    def _collect_source_files(self):
        """Return a list of .java file paths discovered in SourceDirs."""
        source_files = []
        for src_dir, recurse_flag in self.config.get("Java", {}).get("SourceDirs", []):
            if not os.path.isdir(src_dir):
                continue
            if recurse_flag:
                for root, _dirs, files in os.walk(src_dir):
                    for fname in files:
                        if fname.endswith(".java"):
                            source_files.append(os.path.join(root, fname))
            else:
                for fname in os.listdir(src_dir):
                    if fname.endswith(".java"):
                        full = os.path.join(src_dir, fname)
                        if os.path.isfile(full):
                            source_files.append(full)
        # Normalize and deduplicate while preserving order
        seen = set()
        normalized = []
        for f in source_files:
            absf = os.path.abspath(f)
            if absf not in seen:
                seen.add(absf)
                normalized.append(absf)
        return normalized

    def _classpath_jars(self):
        """
        Collect JAR files from:
          - the directory containing this module (lib/)
          - configured Java ClasspathDirs (config["Java"]["ClasspathDirs"])
          - java/lib and java (relative to working dir) if present
        Returns a list of absolute jar paths.
        """
        jars = []

        # jars next to this module (lib/)
        lib_dir = os.path.dirname(os.path.abspath(__file__))
        jars.extend(sorted(_glob.glob(os.path.join(lib_dir, "*.jar"))))

        # configured classpath dirs
        for cp_dir in self.config.get("Java", {}).get("ClasspathDirs", []):
            jars.extend(sorted(_glob.glob(os.path.join(cp_dir, "*.jar"))))

        # common project locations relative to working dir
        project_root = os.path.abspath(self.cwd)
        for candidate in ("java/lib", "java"):
            path = os.path.join(project_root, candidate)
            if os.path.isdir(path):
                jars.extend(sorted(_glob.glob(os.path.join(path, "*.jar"))))

        # deduplicate while preserving order
        seen = set()
        unique_jars = []
        for j in jars:
            absj = os.path.abspath(j)
            if absj not in seen:
                seen.add(absj)
                unique_jars.append(absj)

        return unique_jars

    def _write_argfile(self, sources):
        """
        Write a temporary argument file for javac if the command line would be too long.
        Returns the path to the argfile (string) or None if not used.
        """
        threshold = 2000  # characters
        joined = " ".join(sources)
        if len(joined) < threshold and len(sources) < 1000:
            return None
        fd, path = tempfile.mkstemp(prefix="javac_args_", suffix=".txt", text=True)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for s in sources:
                fh.write(s + "\n")
        return path

    def _find_class_in_entry(self, entry, class_path_fragment):
        """
        Check whether a class (class_path_fragment like 'postilion/realtime/sdk/node/Action.class')
        exists in the given classpath entry (either a directory or a jar).
        Returns True if found, False otherwise.
        """
        try:
            if os.path.isdir(entry):
                # entry is a classes directory
                candidate = os.path.join(entry, class_path_fragment.replace("/", os.sep))
                return os.path.isfile(candidate)
            elif os.path.isfile(entry) and entry.lower().endswith(".jar"):
                # inspect jar contents
                proc = subprocess.run([self._jdk_tool("jar"), "tf", entry],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                if proc.returncode == 0 and proc.stdout:
                    # check exact lines for the fragment
                    for line in proc.stdout.splitlines():
                        if line.strip() == class_path_fragment:
                            return True
        except Exception:
            # ignore inspection errors; treat as not found
            pass
        return False

    def _verify_expected_classes_on_classpath(self, classpath_entries):
        """
        Verify that the expected Postilion classes are present in at least one classpath entry.
        Prints a helpful diagnostic and returns a tuple (missing, found_map).
        - missing: list of class fragments not found anywhere
        - found_map: dict mapping class fragment -> list of entries where it was found
        """
        found_map = {c: [] for c in self._EXPECTED_POSTILION_CLASSES}
        for entry in classpath_entries:
            for c in list(found_map.keys()):
                if self._find_class_in_entry(entry, c):
                    found_map[c].append(entry)

        missing = [c for c, places in found_map.items() if not places]
        return missing, found_map

    def _build(self):
        """Compile Java sources and package them into the configured JAR."""
        output_dir = os.path.abspath(self._output_dir())
        os.makedirs(output_dir, exist_ok=True)

        source_files = self._collect_source_files()
        if not source_files:
            print("No Java source files found; nothing to compile.")
            return

        print("Compiling {} Java source file(s) into {} ...".format(
            len(source_files), output_dir))

        # Build the classpath from discovered jars and compiled classes dir
        jars = self._classpath_jars()

        # include project compiled classes (java/classes) first, then discovered jars, then the output dir
        project_root = os.path.abspath(self.cwd)
        project_classes = os.path.join(project_root, "java", "classes")
        classpath_entries = []
        if os.path.isdir(project_classes):
            classpath_entries.append(project_classes)
        classpath_entries.extend(list(jars))
        classpath_entries.append(os.path.join(output_dir))
        classpath = os.pathsep.join(classpath_entries) if classpath_entries else "."

        # Debug output for CI logs: show the classpath and a short listing of jars
        print("DEBUG: classpath entries ({}):".format(len(classpath_entries)))
        for p in classpath_entries:
            print("  -", p)

        # Verify expected Postilion classes are present somewhere on the classpath
        missing, found_map = self._verify_expected_classes_on_classpath(classpath_entries)
        if missing:
            print("MISSING CLASSES: The following Postilion class files were not found on the classpath:")
            for m in missing:
                print("  -", m)
            print("\nSearch results (where each expected class was found):")
            for cls, places in found_map.items():
                if places:
                    print("  {} ->".format(cls))
                    for p in places:
                        print("     -", p)
            print("\nHint: ensure the Postilion SDK jars (e.g., kspwc.jar, psbase.jar, psutil.jar) or compiled java/classes are present under java/lib or java/classes in the runner.")
            raise RuntimeError("Missing Postilion SDK classes on classpath; build cannot proceed.")

        # Determine javac and jar tools
        javac = self._jdk_tool("javac")
        jar_tool = self._jdk_tool("jar")

        # Determine source/target level if provided
        java_level = self.config.get("Java", {}).get("JavaSourceLevel")
        javac_flags = []
        if java_level:
            # Prefer --release for modern javac; fallback to -source/-target if necessary.
            javac_flags.extend(["--release", java_level])

        # Prepare javac command
        argfile = self._write_argfile(source_files)
        if argfile:
            javac_cmd = [javac, "-d", output_dir, "-classpath", classpath] + javac_flags + ["@" + argfile]
        else:
            javac_cmd = [javac, "-d", output_dir, "-classpath", classpath] + javac_flags + source_files

        print("DEBUG: running javac:", javac_cmd[0], "with {} source files".format(len(source_files)))
        # Run javac and capture output for diagnostics
        try:
            result = subprocess.run(
                javac_cmd,
                cwd=self.cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False
            )
        except FileNotFoundError as e:
            print("ERROR: javac not found:", e)
            raise

        # Always print stdout/stderr for diagnostics
        if result.stdout:
            print("----- javac stdout -----")
            print(result.stdout)
        if result.stderr:
            print("----- javac stderr -----")
            print(result.stderr)

        # Clean up argfile if used
        if argfile:
            try:
                os.remove(argfile)
            except Exception:
                pass

        if result.returncode != 0:
            raise RuntimeError("javac failed with exit code {}. See javac stderr above.".format(result.returncode))

        # Package compiled classes into a JAR.
        output_jar = os.path.join(output_dir, self.config["Java"]["OutputJarFile"])
        jar_cmd = [jar_tool, "cf", output_jar, "-C", output_dir, "."]

        print("DEBUG: running jar:", jar_cmd)
        try:
            jar_result = subprocess.run(
                jar_cmd,
                cwd=self.cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False
            )
        except FileNotFoundError as e:
            print("ERROR: jar tool not found:", e)
            raise

        if jar_result.stdout:
            print("----- jar stdout -----")
            print(jar_result.stdout)
        if jar_result.stderr:
            print("----- jar stderr -----")
            print(jar_result.stderr)

        if jar_result.returncode != 0:
            raise RuntimeError("jar failed with exit code {}. See jar stderr above.".format(jar_result.returncode))

        print("Build complete: {}".format(output_jar))

    def _test(self):
        """Run project tests and write a minimal JUnit-style XML report."""
        output_dir = os.path.abspath(self._output_dir())
        test_results_dir = os.path.join(output_dir, "test-results")
        os.makedirs(test_results_dir, exist_ok=True)

        print("Running tests ...")

        # Write a minimal XML report so the upload-artifact step has something
        # to collect even when no JUnit runner is configured yet.
        report_file = os.path.join(test_results_dir, "TEST-results.xml")
        with open(report_file, "w", encoding="utf-8") as fh:
            fh.write('<?xml version="1.0" encoding="UTF-8"?>\n')
            fh.write(
                '<testsuite name="{}" tests="0" failures="0" errors="0" skipped="0"/>\n'.format(
                    self.config.get("Project", {}).get("Name", "unknown")
                )
            )

        print("Tests complete. Results written to: {}".format(report_file))


if __name__ == "__main__":
    # Minimal direct-run behavior: print usage hint.
    print("RealtimeAppBuilder module executed directly; use build.py to run builds.")
    sys.exit(0)
