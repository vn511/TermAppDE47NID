#!/usr/bin/python
# -*- coding: UTF-8 -*-

#-----------------------------------------------------------------------------#
#                                                                             #
# S1 International IP Holdings Ltd                                            #
# Registration number: 6247089                                                #
# Registered address: 2 City Place, Beehive Ring Road,                        #
#                     Gatwick, West Sussex, RH6 0PA                           #
# Registered in England & Wales                                               #
# Copyright © 2010. S1 International IP Holdings Ltd. All rights reserved.    #
#                                                                             #
# THIS SOFTWARE MAY NOT BE COPIED OR DISTRIBUTED IN ANY FORM WITHOUT THE      #
# WRITTEN PERMISSION OF S1.                                                   #
#                                                                             #
#-----------------------------------------------------------------------------#

import find
import glob
import os
import re
import sys
import xml.dom.minidom
import string
import time
import zipfile

import Shell
import RealtimeAppBuilder
import RealtimeAppBuilderExceptions

################################################################################

INCLUDE_NO_RECURSE	= 0
INCLUDE_RECURSE		= 1
EXCLUDE_NO_RECURSE	= 2
EXCLUDE_RECURSE		= 3

################################################################################
# Provides functionality for building a Realtime application installation.
#
# The defined installation file is parsed and the following changes are made:
class RealtimeAppInstallBuilder:
	
	#---------------------------------------------------------------------------#
	# Initializes the RealtimeAppInstallBuilder instance with the specified
	# configuration dictionary.
	def __init__(this, config):
		
		this.sh = Shell.Shell()
		
		this.config = config
		
	#---------------------------------------------------------------------------#
	# Begins the build process.
	def build(this):
		
		this.validate()
		this.clean()
		
		this.buildProjectFile(
			this.config["ProjectFile"],
			"install.xml")

		this.buildCustomContent()
		this.buildLibraries()

		platform = this.config["Platform"]
		if platform in [RealtimeAppBuilder.WINDOWS_ONLY,RealtimeAppBuilder.ALL_PLATFORMS]:
			this.buildWindowsLauncher()
		if platform in [RealtimeAppBuilder.LINUX_ONLY,RealtimeAppBuilder.AIX_ONLY, RealtimeAppBuilder.ALL_PLATFORMS]: 
			this.buildAIXLauncher()

	#---------------------------------------------------------------------------#
	# Performs custom build operations. Subclasses should override this to
	# perform any custom build operations.
	def buildCustomContent(this):
		this.sh.log(" Building custom content ...")
		
	#---------------------------------------------------------------------------#
	def buildContentJar(this):

		this.sh.log(" Building content jar ...")

		output_dir = this.config["OutputDir"]

		content_jar_dir = this.sh.joinPaths(
			output_dir,
			"content_jar")
		
		sql_dir = this.sh.joinPaths(
			output_dir,
			"sql")		
		
		content_dir = this.sh.joinPaths(
			output_dir,
			"content")

		if this.sh.exists(sql_dir):					
			this.sh.copyDir(sql_dir, content_jar_dir + "\\sql")

		if this.sh.exists(content_dir):				
			this.sh.copyDir(content_dir, content_jar_dir)
		
		this.sh.makeAllDirs(content_jar_dir)
		this.invokeJarCompiler(
			content_jar_dir,
			output_dir,
			"content.jar")

		this.copyLibrary(this.sh.joinPaths(output_dir, "content.jar"))
		this.sh.delFile(this.sh.joinPaths(output_dir, "content.jar"))
		this.sh.delDir(content_jar_dir)
	
	#---------------------------------------------------------------------------#
	# Build the required libraries.
	def buildLibraries(this):
		
		this.sh.log(" Building project libraries ...")
		
		# Copy the libraries to be included in library path for this install.
		for entry in this.config["LibraryPaths"]:
			this.copyLibrary(entry)

		this.config["ClassPaths"] = \
			[(this.config["InstallJar"], RealtimeAppBuilder.ALL_PLATFORMS)] + \
				this.config["ClassPaths"]
				
		if (not this.config["CustomJar"] is None):
			this.config["ClassPaths"] = \
				[(this.config["CustomJar"], RealtimeAppBuilder.ALL_PLATFORMS)] + \
					this.config["ClassPaths"]
				
		# Copy the classpath entries to be included in class path for this
		# install.
		
		for entry in this.config["ClassPaths"]:
			classpath = entry[0]
			this.copyLibrary(classpath)
					
		postilion_dir = this.getPostilionDir()
		
		if (this.config.has_key("IncludePublicKey") and this.config["IncludePublicKey"]):
			destination_dir = this.sh.joinPaths(
				this.config["OutputDir"], 
				"license")
			
			this.sh.makeAllDirs(destination_dir)
			
			this.sh.copyFile(
				this.sh.joinPaths(
					postilion_dir,
					"realtime",
					"license",
					"postilion_license_public.ks"),
				this.sh.joinPaths(destination_dir, "postilion_license_public.ks"),
				True)
			
	#---------------------------------------------------------------------------#
	# Build the Unix install launcher.
	def buildLinuxLauncher(this):
		this.buildAIXLauncher()
	
	#---------------------------------------------------------------------------#
	# Build the AIX install launcher.
	def buildAIXLauncher(this):
			
		this.sh.log(" Building AIX launcher ...")
		
		#
		# Copy the template scripts from the resources folder.
		#
		
		source_dir = this.sh.joinPaths(
			this.getPostilionDir(), 
			"realtime", 
			"resources", 
			"installfw")
		
		destination_dir = this.sh.joinPaths(
			this.config["OutputDir"], 
			"launcher",
			"posix")
		
		setup_executable = this.config["CustomExecutable"]
		setup_executable_data_file = this.config["CustomExecutable"] + ".dat"

		this.sh.makeAllDirs(destination_dir)
		
		this.sh.copyFile(
			this.sh.joinPaths(source_dir, "postsetup.py"),
			this.sh.joinPaths(destination_dir, setup_executable),
			True)
			
		classpath_list_str = ""
      
		for entry in this.config["ClassPaths"]:
			
			(classpath, platform) = entry
			
			if (platform in \
				[RealtimeAppBuilder.ALL_PLATFORMS, RealtimeAppBuilder.LINUX_ONLY, RealtimeAppBuilder.AIX_ONLY]):
				classpath = this.sh.splitPath(classpath)[1]
				classpath = "os.path.join(\"lib\", \"" + classpath + "\")"
				classpath_list_str += "\n\t\t\t\t" + classpath + ","
		
		if (this.config["Project"]["RtfwVersion"] is None):
			required_rtfw_version = "None"
		else:
			required_rtfw_version = "\"" + this.config["Project"]["RtfwVersion"] + "\""
					
		#
		# Sed the scripts with the replacement values.
		#	

		this.sh.sedFile(
			this.sh.joinPaths(destination_dir, setup_executable),
			this.sh.joinPaths(destination_dir, setup_executable),
			[
				("# PostSetup().launch()", "PostSetup().launch()"),
				("swt_win32.jar", "swt_linux.jar"),
				("__NAME__", this.config["Project"]["Name"]),
				("__VERSION__", this.config["Project"]["DisplayVersion"]),
				("__RESPONSE_FILE_REQUIRED__", str(this.config["ResponseFileRequired"])),
				("__REALTIME_RESOURCES_REQUIRED__", str(this.config["DependsOnRealtimeResources"])),
				("__CONTENT_ARCHIVE_BUNDLED__", str(False)),
				("__REQUIRED_RTFW_VERSION__", required_rtfw_version),
				("__CLASSPATH_LIST__", classpath_list_str),
			])	
			
		#
		# Create the installation content archive.
		#
		archive_filename = this.sh.joinPaths(destination_dir, setup_executable_data_file)

		if (this.sh.exists(this.sh.joinPaths(this.config["OutputDir"], "content"))):
			this.appendToArchive(
				archive_filename,
				this.listFiles(this.config["OutputDir"], True, "content"),
				this.config["OutputDir"])

		this.appendToArchive(
			archive_filename,
			this.listFiles(this.config["OutputDir"], True, "lib"),
			this.config["OutputDir"])
				
		if (this.sh.exists(this.sh.joinPaths(this.config["OutputDir"], "license"))):
			this.appendToArchive(
				archive_filename, 
				this.listFiles(this.config["OutputDir"], True, "license"), 
				this.config["OutputDir"])
				
		this.appendToArchive(
			archive_filename,
			this.listFiles(this.config["OutputDir"], True, "scripts"),
			this.config["OutputDir"])
			
		if (this.sh.exists(this.sh.joinPaths(this.config["OutputDir"], "sql"))):
			this.appendToArchive(
				archive_filename,
				this.listFiles(this.config["OutputDir"], True, "sql"),
				this.config["OutputDir"])
		
		#
		# Move setup into the output directory.
		#
		this.sh.convertEOLToPOSIX(
			this.sh.joinPaths(destination_dir, setup_executable),
			this.sh.joinPaths(this.config["OutputDir"], setup_executable))
			
		this.sh.moveFile(
			this.sh.joinPaths(destination_dir, setup_executable_data_file),
			this.sh.joinPaths(this.config["OutputDir"], setup_executable_data_file),
			True)
	
	#---------------------------------------------------------------------------#
	# Build the Windows install launcher.
	def buildWindowsLauncher(this):
		
		this.sh.log(" Building Windows launcher ...")
		
		#
		# Copy the template scripts from the resources folder.
		#
		
		source_dir = this.sh.joinPaths(
			this.getPostilionDir(), 
			"realtime", 
			"resources", 
			"installfw")
		
		destination_dir = this.sh.joinPaths(
			this.config["OutputDir"], 
			"launcher",
			"win32")
		
		this.sh.makeAllDirs(destination_dir)
		
		if (this.config["JavaRuntime"] is not None):
			this.sh.copyDir(
				this.config["JavaRuntime"], 
				this.sh.joinPaths(this.config["OutputDir"], "jre"), 
				True)
					
		this.sh.copyFile(
			this.sh.joinPaths(source_dir, "setup.py"),
			this.sh.joinPaths(destination_dir, "setup.py"),
			True)
		
		this.sh.copyFile(
			this.sh.joinPaths(source_dir, "postsetup.py"),
			this.sh.joinPaths(destination_dir, "postsetup.py"),
			True)
			
		this.sh.copyFile(
			this.sh.joinPaths(source_dir, "postsetupw.py"),
			this.sh.joinPaths(destination_dir, "postsetupw.py"),
			True)
			
		this.sh.copyFile(
			this.sh.joinPaths(source_dir, "postsetupc.py"),
			this.sh.joinPaths(destination_dir, "postsetupc.py"),
			True)
					
		this.sh.copyFile(
			this.sh.joinPaths(source_dir, "setup.ico"),
			this.sh.joinPaths(destination_dir, "setup.ico"),
			True)
			
		if (this.config["Project"]["BrandingStyle"] == "up"):
			source_up_postsetup_dir = this.sh.joinPaths(
				this.getPostilionDir(), 
				"realtime",
				"resources",
				"up",
				"installfw")
			this.sh.copyFile(
				this.sh.joinPaths(source_up_postsetup_dir, "postsetup.bmp"),
				this.sh.joinPaths(destination_dir, "postsetup.bmp"),
				True)
		else:
			this.sh.copyFile(
				this.sh.joinPaths(source_dir, "postsetup.bmp"),
				this.sh.joinPaths(destination_dir, "postsetup.bmp"),
				True)
		
		classpath_list_str = ""
      
		for entry in this.config["ClassPaths"]:
			
			(classpath, platform) = entry
			
			if (platform in [RealtimeAppBuilder.ALL_PLATFORMS, RealtimeAppBuilder.WINDOWS_ONLY]):
				classpath = this.sh.splitPath(classpath)[1]
				classpath = "os.path.join(\"lib\", \"" + classpath + "\")"
				classpath_list_str += "\n\t\t\t\t" + classpath + ","
		   
		#
		# Sed the scripts with the replacement values.
		#	
		this.sh.sedFile(
			this.sh.joinPaths(destination_dir, "setup.py"),
			this.sh.joinPaths(destination_dir, "setup.py"),
			[
				("__VERSION__", this.config["Project"]["DisplayVersion"]),
				("__COPYRIGHT__", "Copyright (c) " + time.strftime("%Y")),
				("__NAME__", this.config["Project"]["Name"]),
				("__EXECUTABLE__", this.config["CustomExecutable"]),
			])			
		
		if (this.config["Project"]["RtfwVersion"] is None):
			required_rtfw_version = "None"
		else:
			required_rtfw_version = "\"" + this.config["Project"]["RtfwVersion"] + "\""
			
		this.sh.sedFile(
			this.sh.joinPaths(destination_dir, "postsetup.py"),
			this.sh.joinPaths(destination_dir, "postsetup.py"),
			[
				("__VERSION__", this.config["Project"]["DisplayVersion"]),
				("__COPYRIGHT__", "Copyright (c) " + time.strftime("%Y")),
				("__NAME__", this.config["Project"]["Name"]),
				("__RESPONSE_FILE_REQUIRED__", str(this.config["ResponseFileRequired"])),
				("__REALTIME_RESOURCES_REQUIRED__", str(this.config["DependsOnRealtimeResources"])),
				("__CONTENT_ARCHIVE_BUNDLED__", str(this.config["BundleContentArchive"])),
				("__REQUIRED_RTFW_VERSION__", required_rtfw_version),
				("__CLASSPATH_LIST__", classpath_list_str),
			])
		
		this.sh.sedFile(
			this.sh.joinPaths(destination_dir, "postsetupw.py"),
			this.sh.joinPaths(destination_dir, "postsetupw.py"),
			[
				("__CONTENT_ARCHIVE_BUNDLED__", str(this.config["BundleContentArchive"])),
			])
			
		#
		# Invoke the py2exe compiler using the generated setup file.
		#
		this.sh.pushDir(destination_dir)
      
		command = "python setup.py py2exe --dist-dir ."
      
		line_counter = 0
		
		for line in os.popen3(command)[1].readlines():
			line_counter = line_counter + 1
			line = line.rstrip()
			this.sh.log(" " + line)
		
		if (line_counter == 0):
			raise RealtimeAppBuilderExceptions.BuildError("py2exe is not installed. Please install it and then run the build process again.")
		      
		this.sh.popDir()
	
		setup_executable = this.config["CustomExecutable"] + ".exe"
		setup_console_executable = this.config["CustomExecutable"] + "c.exe"
	
		#
		# Include the installation content into the launcher executable
		# if the "BundleContentArchive" option is true.
		#
		if (this.config["BundleContentArchive"]):
			# Content will be included in the launcher executable.
			archive_filename = setup_executable
		else:
			# Content will be included in a zip file separate from the launcher executable.
			archive_filename = this.config["CustomExecutable"] + ".zip"
		
		archive_path = this.sh.joinPaths(destination_dir, archive_filename)
		
		if (this.sh.exists(this.sh.joinPaths(this.config["OutputDir"], "content"))):
			this.appendToArchive(
				archive_path,
				this.listFiles(this.config["OutputDir"], True, "content"),
				this.config["OutputDir"])
		
		if (this.sh.exists(this.sh.joinPaths(this.config["OutputDir"], "jre"))):
			this.appendToArchive(
				archive_path, 
				this.listFiles(this.config["OutputDir"], True, "jre"), 
				this.config["OutputDir"])

		this.appendToArchive(
			archive_path,
			this.listFiles(this.config["OutputDir"], True, "lib"),
			this.config["OutputDir"])
			
		if (this.sh.exists(this.sh.joinPaths(this.config["OutputDir"], "license"))):
			this.appendToArchive(
				archive_path, 
				this.listFiles(this.config["OutputDir"], True, "license"), 
				this.config["OutputDir"])
				
		this.appendToArchive(
			archive_path,
			this.listFiles(this.config["OutputDir"], True, "scripts"),
			this.config["OutputDir"])
			
		if (this.sh.exists(this.sh.joinPaths(this.config["OutputDir"], "sql"))):
			this.appendToArchive(
				archive_path,
				this.listFiles(this.config["OutputDir"], True, "sql"),
				this.config["OutputDir"])
		
		#
		# Move the setup.exe and setupc.exe into the output directory.
		#
		this.sh.moveFile(
			this.sh.joinPaths(destination_dir, setup_executable),
			this.sh.joinPaths(this.config["OutputDir"], setup_executable),
			True)
			
		this.sh.moveFile(
			this.sh.joinPaths(destination_dir, setup_console_executable),
			this.sh.joinPaths(this.config["OutputDir"], setup_console_executable),
			True)
		
		#
		# If the installation content is *not* included in the launcher executable
		# then it is necessary to copy the zip file it is included in.
		#
			
		if (not this.config["BundleContentArchive"]):
			this.sh.moveFile(
				archive_path,
				this.sh.joinPaths(this.config["OutputDir"], archive_filename),
				True)
			
	#---------------------------------------------------------------------------#
	# Returns a list of all files in the source directory. If the recurse flag is 
	# true, all files in any subdirectories will be included as well.
	def listFiles(this, source_dir, recurse=False, nested_dir=""):
		
		filenames = []
			
		for filename in os.listdir(os.path.join(source_dir, nested_dir)):
			
			path = os.path.join(source_dir, nested_dir, filename)
			
			if (os.path.isdir(path)):
				if (recurse):
					filenames += this.listFiles(
						source_dir, 
						recurse, 
						os.path.join(nested_dir, filename))
			else:
				filenames.append(os.path.join(nested_dir, filename))
			
		return filenames
	
	#---------------------------------------------------------------------------#
	# Appends each of the files in the filenames list to the specified archive.
	def appendToArchive(this, archive_filename, filenames, relative_dir=None):
		
		if (not os.path.exists(archive_filename)):
			archive = zipfile.ZipFile(archive_filename, "w", zipfile.ZIP_DEFLATED)
		else:
			archive = zipfile.ZipFile(archive_filename, "a", zipfile.ZIP_DEFLATED)
		
		for filename in filenames:
			if (relative_dir is not None):
				archive.write(os.path.join(relative_dir, filename), filename)
			else:
				archive.write(filename)
		
		archive.close()
		
	#---------------------------------------------------------------------------#
	# Build the specified project file.
	def buildProjectFile(this, from_file, to_file, imported = False):
		
		this.sh.log(" Building project file \"" + to_file + "\" ...")
		
		output_dir = this.sh.joinPaths(this.config["OutputDir"], "scripts")
		this.sh.makeAllDirs(output_dir)
		
		reader = ScriptReader(from_file, imported)
		
		reader.read()
		
		project = reader.getProject()
		
		if (project is None):
			raise RealtimeAppInstallBuilderException(
				"No project element present in project file \"" + 
					this.config["ProjectFile"] + "\".")

		if (this.config.has_key("ProjectEdition")):
			project.setEdition(this.config["ProjectEdition"])
	
		project.build(this.config, project.getEdition())
		
		writer = ScriptWriter(project)
			
		writer.write(this.sh.joinPaths(output_dir, to_file))
		
	#---------------------------------------------------------------------------#
	# Cleans the output directory.
	def clean(this):
		if (this.sh.exists(this.config["OutputDir"])):
			this.sh.log(" Cleaning output directory ...")
			this.sh.delDir(this.sh.joinPaths(this.config["OutputDir"], "lib"))
			this.sh.delDir(this.sh.joinPaths(this.config["OutputDir"], "scripts"))
			this.sh.delDir(this.sh.joinPaths(this.config["OutputDir"], "content"))
			this.sh.delDir(this.sh.joinPaths(this.config["OutputDir"], "launcher"))
			this.sh.delDir(this.sh.joinPaths(this.config["OutputDir"], "jre"))
			this.sh.delFiles(this.sh.joinPaths(this.config["OutputDir"], "*.*"))

	#---------------------------------------------------------------------------#
	# Copies the specified source into the library directory.
	def copyLibrary(this, source):
		
		this.sh.makeAllDirs(this.sh.joinPaths(this.config["OutputDir"], "lib"))
		
		this.sh.copyFile(
			source,
			this.sh.joinPaths(this.config["OutputDir"], "lib"),
			True)
			
		# make the file writable so it can be clobbered later by the cleaner.
		filename = this.sh.splitPath(source)[1]
		os.chmod(this.sh.joinPaths(this.config["OutputDir"], "lib", filename), 0755)
		
	#---------------------------------------------------------------------------#
	# Returns the POSTILIONDIR environment variable.
	def getPostilionDir(this):
		
		postilion_dir = this.sh.getEnvVar("POSTILIONDIR", None)

		if (postilion_dir is None):
			raise RealtimeAppInstallBuilderException(
				"Unable to retrieve the POSTILIONDIR environment variable.")
				
		return postilion_dir 
					
	#---------------------------------------------------------------------------#
	# Initialize the configuration dictionary.
	def validate(this):
		
		if (not this.config.has_key("ProjectFile")):
			raise RealtimeAppInstallBuilderException(
				"Required configuration key \"ProjectFile\" not present.")

		if (not this.config.has_key("OutputDir")):
			raise RealtimeAppInstallBuilderException(
				"Required configuration key \"OutputDir\" not present.")

		if (not this.config.has_key("JDKHome")):
			raise RealtimeAppInstallBuilderException(
				"Required configuration key \"JDKHome\" not present.")				
				
		if (not this.config.has_key("InstallJar")):
			raise RealtimeAppInstallBuilderException(
				"Required configuration key \"InstallJar\" not present.")

	#---------------------------------------------------------------------------#
	# Converts a "SourceDir" entry structured as a list of pairs consisting of
	# a directory and an inclusion/exclusion flag (INCLUDE_NO_RECURSE etc).
	#
	# Returns an expanded list of directories representing all directories
	# specified for inclusion, and their sub-directories where required.
	def generateSourceDirList(this, source_dirs):
		included_source_dirs = []
		excluded_source_dirs = []

		for (source_dir, option) in source_dirs:

			if (option == INCLUDE_NO_RECURSE):
				if (source_dir not in included_source_dirs):
					included_source_dirs.append(source_dir)
			elif (option == INCLUDE_RECURSE):
				for (root, dir, files) in os.walk(source_dir):
					if (root not in included_source_dirs):
						included_source_dirs.append(root)
			elif (option == EXCLUDE_NO_RECURSE):
				if (source_dir not in excluded_source_dirs):
					excluded_source_dirs.append(source_dir)
			elif (option == EXCLUDE_RECURSE):
				for (root, dir, files) in os.walk(source_dir):
					if (root not in excluded_source_dirs):
						excluded_source_dirs.append(root)

		for source_dir in excluded_source_dirs:
			included_source_dirs.remove(source_dir)

		return included_source_dirs
	
	#---------------------------------------------------------------------------#
	# Invokes the JAR compiler to create a JAR Archive from a set of files.
	def invokeJarCompiler(this, classes_dir, output_dir, jar_name, manifest=None, flags=None):
		included_source_dirs = this.generateSourceDirList([(classes_dir, INCLUDE_RECURSE)])

		source_file_count = 0
		for source_dir in included_source_dirs:
			class_file_list = glob.glob(this.sh.joinPaths(source_dir, "*.*"))
			source_file_count = source_file_count + len(class_file_list)
			#for java_file in java_file_list:
			#	os.write(source_dirs_file, java_file + "\n")

		# Ensure Jar compiler present.
		jar = this.sh.joinPaths(this.config["JDKHome"], "bin", "jar.exe")

		if (not this.sh.isFile(jar)):
			raise RealtimeAppBuilderExceptions.BuildError("Unable to locate jar.exe in " + os.path.dirname(jar) + ".")

		# Initialize the class output directory.
		this.sh.makeAllDirs(output_dir)

		# Initialize the full jar filename.
		jar_output_file = this.sh.joinPaths(output_dir, jar_name)

		# Check for a manifest file
		manifest_flag = ""
		manifest_file = ""
		if (manifest is not None):
			manifest_flag = "m"
			manifest_file = manifest

		# Initialize any flags which should be passed to the jar creator.
		if (flags is None):
			flags = "-cvf%s \"%s\" \"%s\"" % (manifest_flag, jar_output_file, manifest_file)

		# Construct the command to be passed to the jar compiler.
		command = "\"\"%s\" %s -C %s .\"" % (jar, flags, classes_dir)

		# Display the java compiler configuration.
		this.sh.log(" Archiver           : " + jar)
		this.sh.log(" Flags              : " + flags)
		this.sh.log(" Base Directory     : " + classes_dir)
		if (manifest is not None):
			this.sh.log(" Manifest           : " + manifest)

		this.sh.log("")
		this.sh.log(" Creating JAR file (%d file(s))..." % (source_file_count))
		this.sh.log("")

		# Execute the command and gather any erroneous output.
		errors = []
		warnings = []
		notes = []

		for line in os.popen3(command)[2].readlines():

			line = line[:-1]

			line_array = string.split(line, ":")

			if (this.sh.isFile(string.strip(line_array[0]))):
				if (string.strip(line_array[2]) == "warning"):
					warnings.append(
						" Warning : " + string.strip(line_array[3]) + "\n" + \
						"           " + string.strip(line_array[0]) + " (Line " + string.strip(line_array[1]) + ")")
				else:
					errors.append(
						" Error :   " + string.strip(line_array[2]) + "\n" + \
						"           " + string.strip(line_array[0]) + " (Line " + string.strip(line_array[1]) + ")")

			if (string.strip(line_array[0]) == "Note"):
				notes.append(" Note    : " + string.strip(line_array[1]))

		for error in errors:
			this.sh.log(error)

		if (len(errors) > 0):
			this.sh.log("")

		for warning in warnings:
			this.sh.log(warning)

		if (len(warnings) > 0):
			this.sh.log("")

		for note in notes:
			this.sh.log(note)

		this.sh.log("")
		this.sh.log(" Completed with %d error(s) and %d warning(s)." % (len(errors), len(warnings)))
				
################################################################################
# Provides an exception raised by the RealtimeAppInstallBuilder should an 
# exception while building the installation.
class RealtimeAppInstallBuilderException(Exception):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg = None):
		
		Exception.__init__(this)
		
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		
		return str(this.msg)			
		
################################################################################
# Allows for a project script to be read.
class ScriptReader:
	
	#---------------------------------------------------------------------------#
	# Initializes the ScriptReader for the specified filename.
	def __init__(this, filename, imported = False):
		
		this.sh = Shell.Shell()
		
		this.filename = filename;
		
		this.project = None
		
		this.imported = imported

	#---------------------------------------------------------------------------#
	# Returns the filename of the file to be read.
	def getFilename(this):
		return this.filename
		
	#---------------------------------------------------------------------------#
	# Returns the project element; None is no project element exists.
	def getProject(this):
		return this.project
			
	#---------------------------------------------------------------------------#
	# Reads the specified filename, populating the internal data structures.
	def read(this):
		
		if (this.filename is None):
			raise ScriptReaderException("No filename has been specified.")
				
		if (not this.sh.exists(this.filename)):
			raise ScriptReaderException(
				"The specified filename \"" + this.filename + "\" does not exist.")

		if (not this.sh.isFile(this.filename)):
			raise ScriptReaderException(
				"The specified filename \"" + this.filename + "\" does not a file.")
		
		document = xml.dom.minidom.parse(this.filename)
		
		xml_root = document.documentElement
		
		if (xml_root.tagName.lower() != "project"):
			raise ScriptReaderException(
				"Invalid root element \"" + xml_root.tagName + 
					"\"; \"project\" expected.")
					
		this.project = ProjectElement(this.imported)
		
		this.project.fromXmlElement(this, xml_root)
		
################################################################################
# Provides an exception raised by the ScriptReader should an exception 
# occur while reading in the install script.
class ScriptReaderException(Exception):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg = None):
		
		Exception.__init__(this)
		
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		
		return str(this.msg)			
		
################################################################################
# Allows for a project script to be written from a ProjectElement instance.
class ScriptWriter:
	
	#---------------------------------------------------------------------------#
	# Initializes the ScriptWriter for the specified filename.
	def __init__(this, project):
		
		this.sh = Shell.Shell()
		
		this.project = project
		
	#---------------------------------------------------------------------------#
	# Returns the DOMImplementation to be used by the ScriptWriter class.
	# Subclasses should override this file should they wish to use a third-party
	# implementation.
	def getDOMImplementation(this):
		return xml.dom.getDOMImplementation()
		
	#---------------------------------------------------------------------------#
	# Sets the project element.
	def setProject(this, project):
		this.project = project
			
	#---------------------------------------------------------------------------#
	# Writes the project script to the specified filename.
	def write(this, filename):
		
		if (filename is None):
			raise ScriptReaderException("No filename has been specified.")
				
		if (this.project is None):
			raise ScriptReaderException("No project has been specified.")
		
		dom_implementation = this.getDOMImplementation()
		
		document = dom_implementation.createDocument(None, None, None)
		
		document.appendChild(this.project.toXmlElement(this.project.getEdition())[0])
					
		output_file = open(filename, "w+")
		
		output_file.write(document.toprettyxml("   "));
		
		output_file.close()
		
################################################################################
# Provides an exception raised by the ScriptWriter should an exception 
# occur while reading in the install script.
class ScriptWriterException(Exception):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg = None):
		
		Exception.__init__(this)
		
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		
		return str(this.msg)			
		
################################################################################
# Represents an element in the installation script.
class Element:
	
	#---------------------------------------------------------------------------#
	# Initializes the Element instance with the specified name.
	def __init__(this, name):
		
		this.reader = None
		
		this.name = name
		
		this.elements = []
		
		this.attributes = {}
		
		this.text = None
		
		this.sh = Shell.Shell()
	
	#---------------------------------------------------------------------------#
	# Adds a child element.
	def addElement(this, element):
		
		if (not isinstance(element, Element)):
			raise ElementException("Specified element is not of type Element")
			
		this.elements.append(element)
		
	#---------------------------------------------------------------------------#
	# Allows for the contents of the element to be built during the build 
	# process. Subclasses should implement this method to ensure that the 
	# necessary steps are carried out during the build process.
	def build(this, config, edition):
		
		if (edition is not None):
			if (this.attributes.has_key("edition")):
				if (this.attributes["edition"].lower() != edition.lower()):
					return
		
		for child_element in this.elements:
			child_element.build(config, edition)
		
	#---------------------------------------------------------------------------#
	# Reads the contents of the XML element into the Element instance.
	def fromXmlElement(this, reader, xml_element):
		
		this.setReader(reader)
		
		xml_attribute_map = xml_element.attributes
		
		for i in range(xml_attribute_map.length):
		
			xml_attribute = xml_attribute_map.item(i)
		
			this.setAttribute(xml_attribute.nodeName, xml_attribute.nodeValue)
						
		for xml_child_element in xml_element.childNodes:			
			
			if (xml_child_element.nodeType == xml.dom.minidom.Node.TEXT_NODE):
	
				if (len(xml_child_element.nodeValue.strip()) > 0):				
					this.text = xml_child_element.nodeValue.strip()
			
			if (xml_child_element.nodeType == xml.dom.minidom.Node.ELEMENT_NODE):
				
				element = None
				
				if (xml_child_element.nodeName.lower() == "copy"):
					element = CopyElement()
				elif (xml_child_element.nodeName.lower() == "sql"):
					element = SqlElement()
				elif (xml_child_element.nodeName.lower() == "import"):
					element = ImportElement()
				else:
					element = Element(xml_child_element.nodeName)
					
				element.fromXmlElement(reader, xml_child_element)
				
				this.addElement(element)
	
	#---------------------------------------------------------------------------#
	# Returns the value of the attribute with the specified name; None if no
	# attribute with the specified name exists.
	def getAttribute(this, name):
		
		if (not this.attributes.has_key(name)):
			return None
		
		return this.attributes[name]
		
	#---------------------------------------------------------------------------#
	# Return the attribute map.
	def getAttributes(this):
		return this.attributes
		
	#---------------------------------------------------------------------------#
	# Returns the list of child elements.
	def getElements(this):
		return this.elements
		
	#---------------------------------------------------------------------------#
	# Returns the element name.
	def getName(this):
		return this.name
	
	#---------------------------------------------------------------------------#
	# Returns the associated ScriptReader instance, if one exists; otherwise 
	# None.
	def getReader(this):
		return this.reader
	
	#---------------------------------------------------------------------------#
	# Returns the element text.
	def getText(this):
		return this.text

	#---------------------------------------------------------------------------#
	# Interpret the specified filename as a file relative to the given file
	# unless the filename already represents an absolute filename.
	def resolveFile(this, file, filename):
		
		filename = filename.replace("/", "\\");
		
		if (this.sh.isAbsPath(filename)):
			return this.sh.normPath(filename)
				
		if (file is None):
			return filename
		
		if (this.sh.isFile(file)):
			file = this.sh.splitPath(file)[0]
		
		abs_file = this.sh.absPath(file)
		
		tokens = filename.split("\\")
		
		for token in tokens:
			if (token == ".."):
				abs_file = this.sh.splitPath(abs_file)[0]
			elif (token == "."):
				pass
			else:
				abs_file = this.sh.joinPaths(abs_file, token)
		
		return this.sh.normPath(abs_file)
			
	#---------------------------------------------------------------------------#
	# Sets an attribute with the specified name and value. Should the attribute
	# already exists, it will be overwritten.
	def setAttribute(this, name, value):
		this.attributes[name] = value
		
	#---------------------------------------------------------------------------#
	# Sets the assciated ScriptReader instance.
	def setReader(this, reader):
		this.reader = reader	
		
	#---------------------------------------------------------------------------#
	# Sets the element text.
	def setText(this, text):
		this.text = text
		
	#---------------------------------------------------------------------------#
	# Writes the contents of the Element instance to an XML element. The edition
	# key is passed through to allow for actions to be excluded from the edition
	# build.
	def toXmlElement(this, edition):
				
		if (edition is not None):
			if (this.attributes.has_key("edition")):
				if (this.attributes["edition"].lower() != edition.lower()):
					return []
				
		xml_element = xml.dom.minidom.Element(this.name)
		
		for attribute_name in this.attributes.keys():
			
			attribute = xml.dom.minidom.Attr(attribute_name)
			
			attribute.nodeValue = this.attributes[attribute_name]
			
			xml_element.setAttributeNode(attribute)
			
		for element in this.elements:
			
			for xml_child_element in element.toXmlElement(edition):					
				xml_element.appendChild(xml_child_element)
				
		if (this.text is not None):
			
			xml_text_element = xml.dom.minidom.Text()
			xml_text_element.data = this.text
			xml_element.appendChild(xml_text_element)
		
		return [xml_element]
		
################################################################################
# Provides an exception raised by the Element should an exception occur.
class ElementException(Exception):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg = None):
		
		Exception.__init__(this)
		
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		
		return str(this.msg)		
		
################################################################################
# Represent the copy element in the project file.
class CopyElement(Element):
	
	#---------------------------------------------------------------------------#
	# Initializes the CopyElement in the project file.
	def __init__(this):
		
		Element.__init__(this, "copy")
		
		this.file = None
		
		this.base_dir = None
		
		this.to_dir = None
		
		this.to_file = None
		
		this.filesets = []
		this.filtersets = []
		
		this.passthroughfilesets = []
		
		this.file_map = {}
	
	#---------------------------------------------------------------------------#
	# Adds a FileSet.
	def addFileSet(this, fileset):
		
		if (not isinstance(fileset, FileSet)):
			raise CopyElementException("Specified fileset is not of type FileSet")
		
		this.filesets.append(fileset)
		
	#---------------------------------------------------------------------------#
	# Adds a FilterSet.
	def addFilterSet(this, filterset):
		
		if (not isinstance(filterset, FilterSet)):
			raise CopyElementException("Specified filterset is not of type FilterSet")
		
		this.filtersets.append(filterset)
	
	#---------------------------------------------------------------------------#
	# Overrides the Element#build(config) method to ensure that the copy element
	# is built correctly.
	def build(this, config, edition):
		
		if (edition is not None):
			if (this.attributes.has_key("edition")):
				if (this.attributes["edition"].lower() != edition.lower()):
					return
	
		if (this.file is not None):
			if (this.startsWithProperty(this.file)):
				this.file_map[this.file] = this.to_file
				return
	
		if (this.file is not None):
						
			if (this.to_file is None):
				this.to_file = this.sh.joinPaths(
					this.to_dir, 
					this.sh.splitPath(this.file)[1])
					
			this.addFileToMap(
				this.sh.splitPath(this.file)[0],
				config["OutputDir"], 
				this.sh.splitPath(this.file)[1])
							
		else:
		
			for fileset in this.filesets:
				
				scanner = fileset.getDirectoryScanner()
				
				if (scanner is None):
					
					this.passthroughfilesets.append(fileset)
					
				else:

					source_dir = fileset.getBaseDir()
					
					files = scanner.getIncludedFiles()
		
					if (len(files) == 0):
						raise RealtimeAppInstallBuilderException(
						"No files could be matched for the fileset \"" + 
							str(fileset) + "\".")
							
					for file in files:
						this.addFileToMap(
							source_dir,
							config["OutputDir"], 
							file)

			this.base_dir = this.getContentFile(this.to_dir)

	#---------------------------------------------------------------------------#
	# Adds the specified file to the file map.
	def addFileToMap(this, source_dir, output_dir, file):
		
		source_file = this.sh.normPath(
			this.sh.joinPaths(source_dir, file))
		
		if (this.to_file is None):
			destination_file = this.sh.normPath(
				this.sh.joinPaths(this.to_dir, file))
		else:
			destination_file = this.to_file
		
		content_file = this.getContentFile(destination_file)
		content_file = string.replace(content_file, " ", "_")
		
		content_file_mask = "%s.*" % (
			this.sh.splitExt(this.sh.joinPaths(
				output_dir, 
				content_file))[0])
		
		content_file = "%s.%03d" % (
			this.sh.splitExt(this.sh.joinPaths(
				output_dir, 
				content_file))[0],
			len(glob.glob(content_file_mask)) + 1)

		this.sh.makeAllDirs(this.sh.splitPath(content_file)[0])
			
		this.sh.copyFile(source_file, content_file, True)
		
		content_file = this.sh.joinPaths(
			"..",
			this.removeLeadingPath(
				output_dir,
				content_file))

		this.file_map[content_file] = destination_file
		
	#---------------------------------------------------------------------------#
	# Reads the contents of the XML element into the Element instance.
	def fromXmlElement(this, reader, xml_element):
		
		this.setReader(reader)
		
		xml_attribute_map = xml_element.attributes

		for i in range(xml_attribute_map.length):
				
			xml_attribute = xml_attribute_map.item(i)
			
			if (xml_attribute.nodeName == "file"):
				this.setFile(this.resolveFile(
					reader.getFilename(),
					xml_attribute.nodeValue))
			elif (xml_attribute.nodeName == "tofile"):
				this.setToFile(xml_attribute.nodeValue)
			elif (xml_attribute.nodeName == "todir"):
				this.setToDir(xml_attribute.nodeValue)
			else:	
				this.setAttribute(xml_attribute.nodeName, xml_attribute.nodeValue)
		
		for fileset_element in xml_element.getElementsByTagName("fileset"):
			
			fileset = FileSet()

			if (fileset_element.getAttribute("dir") != ""):
				fileset.setBaseDir(this.resolveFile(
					reader.getFilename(),
					fileset_element.getAttribute("dir")))
				fileset.setDir(fileset_element.getAttribute("dir"))

			for include_element in fileset_element.getElementsByTagName("include"):
				if (include_element.getAttribute("name") != ""):
					fileset.addInclude(include_element.getAttribute("name"))

			for exclude_element in fileset_element.getElementsByTagName("exclude"):
				if (exclude_element.getAttribute("name") != ""):
					fileset.addExclude(exclude_element.getAttribute("name"))
				
			this.addFileSet(fileset)
			
		for filterset_element in xml_element.getElementsByTagName("filterset"):
			
			filterset = FilterSet()
			
			for filter_element in filterset_element.getElementsByTagName("filter"):
				
				filter = Filter()
				
				filter.setToken(filter_element.getAttribute("token"))
				filter.setValue(filter_element.getAttribute("value"))
				
				filterset.addFilter(filter)

			this.addFilterSet(filterset)

	#---------------------------------------------------------------------------#
	# Returns the resource location from the specified output directory and
	# content filename.
	def getResourceLocation(this, content_file):
		
		property_pattern = re.compile("\\$\\{(.*?)\\}")
				
		resource_file = ""
		content_file = string.lstrip(content_file,"content\\")
		
		for token in this.tokenizePath(content_file):

			property_match = property_pattern.match(token)
			
			if (property_match is not None):
				resource_file = resource_file + "/" + property_match.group(1)
			else:
				resource_file = resource_file + "/" + token				
		
		if (resource_file[0] == "/"):
			resource_file = resource_file[1:len(resource_file)]
			
		return resource_file
	
	#---------------------------------------------------------------------------#
	# Returns the content filename from the specified output directory and 
	# destination filename.
	def getContentFile(this, destination_file):			
		
		property_pattern = re.compile("\\$\\{(.*?)\\}")
		
		content_file = this.sh.joinPaths("content")
		
		for token in this.tokenizePath(destination_file):
			
			property_match = property_pattern.match(token)
			
			if (property_match is not None):
				content_file = this.sh.joinPaths(
					content_file, 
					property_match.group(1))
			else:
				content_file = this.sh.joinPaths(content_file, token)
		
		return content_file
		
	#---------------------------------------------------------------------------#
	# Removes the specified leading path from the specified path.
	def removeLeadingPath(this, leading_path, path):
		
		leading_pathname = this.sh.normPath(leading_path)
		
		pathname = this.sh.normPath(path)
		
		if (leading_pathname == pathname):
			return ""
			
		if (not leading_pathname.endswith("\\")):
			leading_pathname += "\\"
		
		if (pathname.startswith(leading_pathname)):
			return pathname[len(leading_pathname):]

		return pathname 
				
	#---------------------------------------------------------------------------#
	# Sets the file to be copied
	def setFile(this, file):
		this.file = file
		
	#---------------------------------------------------------------------------#
	# Sets the destination directory.
	def setToDir(this, to_dir):
		this.to_dir = to_dir
		
	#---------------------------------------------------------------------------#
	# Sets the destination file.
	def setToFile(this, to_file):
		if (to_file is not None):
			if (len(to_file) == 0):
				to_file = None
		
		this.to_file = to_file
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the path starts with a property.
	def startsWithProperty(this, path):
		return re.compile("\\$\\{.*?\\}").match(this.tokenizePath(path)[0]) is not None
		
	#---------------------------------------------------------------------------#
	# We override Element.resolveFile as we don't want to copy files that start
	# with a property
	def resolveFile(this, file, filename):
	
		filename = filename.replace("/", "\\");

		if (this.startsWithProperty(filename)):
			return this.sh.normPath(filename)
		else:
			return Element.resolveFile(this,file,filename)

	#---------------------------------------------------------------------------#
	# Writes the contents of the CopyElement instance to an XML element or
	# list of XML elements.
	def toXmlElement(this, edition):
				
		if (edition is not None):
			if (this.attributes.has_key("edition")):
				if (this.attributes["edition"].lower() != edition.lower()):
					return []
				
		xml_elements = []
				
		content_files = this.file_map.keys()
		
		if (len(content_files) > 0):
			
			content_files.sort()
					
			for content_file in content_files:
				
				xml_element = xml.dom.minidom.Element(this.name)
			
				file_attr = xml.dom.minidom.Attr("file")
				file_attr.nodeValue = content_file
				xml_element.setAttributeNode(file_attr)
	
				to_file_attr = xml.dom.minidom.Attr("tofile")
				to_file_attr.nodeValue = this.file_map[content_file]
				xml_element.setAttributeNode(to_file_attr)
				
				for attribute_name in this.attributes.keys():
				
					attribute = xml.dom.minidom.Attr(attribute_name)
					
					attribute.nodeValue = this.attributes[attribute_name]
					
					xml_element.setAttributeNode(attribute)
	
				#
				# apply the filtersets
				#
				for filter_set in this.filtersets:
					
					filterset_element = xml.dom.minidom.Element("filterset")
	
					for filter in filter_set.getFilters():
						
						filter_element = xml.dom.minidom.Element("filter")
	
						filter_attr = xml.dom.minidom.Attr("token")
						filter_attr.nodeValue = filter.getToken()
						filter_element.setAttributeNode(filter_attr)
	
						filter_attr = xml.dom.minidom.Attr("value")
						filter_attr.nodeValue = filter.getValue()
						filter_element.setAttributeNode(filter_attr)
						
						filterset_element.appendChild(filter_element)
										
					xml_element.appendChild(filterset_element)
	
				xml_elements.append(xml_element)
				
		else:
				
			#
			# apply the pass-through filesets
			#
			for fileset in this.passthroughfilesets:
				
				xml_element = xml.dom.minidom.Element(this.name)
				
				to_dir_attr = xml.dom.minidom.Attr("todir")
				to_dir_attr.nodeValue = this.to_dir
				xml_element.setAttributeNode(to_dir_attr)
				
				fileset_element = xml.dom.minidom.Element("fileset")
				
				fileset_attr = xml.dom.minidom.Attr("dir")
				fileset_attr.nodeValue = fileset.getDir()
				
				fileset_element.setAttributeNode(fileset_attr)

				for include in fileset.getIncludes():
					
					include_element = xml.dom.minidom.Element("include")

					include_attr = xml.dom.minidom.Attr("name")
					include_attr.nodeValue = include
					
					include_element.setAttributeNode(include_attr)
					fileset_element.appendChild(include_element)
					
				for exclude in fileset.getExcludes():
					
					exclude_element = xml.dom.minidom.Element("exclude")
					
					exclude_attr = xml.dom.minidom.Attr("name")
					exclude_attr.nodeValue = exclude
					
					exclude_element.setAttributeNode(exclude_attr)
					fileset_element.appendChild(exclude_element)
										
				xml_element.appendChild(fileset_element)
				xml_elements.append(xml_element)
				
		return xml_elements
		
	#---------------------------------------------------------------------------#
	# Splits the specified path into a list of tokens, separating it on the
	# file separator.
	def tokenizePath(this, path):
		return path.split('\\')
			
################################################################################
# Provides an exception raised by the CopyElement should an exception occur.
class CopyElementException(ElementException):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg = None):
		
		ElementException.__init__(this)
		
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		
		return str(this.msg)		

################################################################################
# Represents a Import element.
class ImportElement(Element):
	
	#---------------------------------------------------------------------------#
	# Initialised the Import instance.
	def __init__(this):
		
		Element.__init__(this, "import")
		
	#---------------------------------------------------------------------------#
	# Overrides the Element#build(config) method to ensure that the copy element
	# is built correctly.
	def build(this, config, edition):
		
		#
		# First check that processing of this element is optional.
		#
		filename = this.resolveFile(
			this.getReader().getFilename(),
			this.attributes["file"])
		
		if ((this.attributes.has_key("optional") and 
			  (this.attributes["optional"] == "true"))):
			if (not this.sh.isFile(filename)):
				return

		file = this.sh.splitPath(filename)[1]
		source_dir = this.sh.splitPath(filename)[0]

		#
		# Invoke the installer script.
		#
		install_builder = RealtimeAppInstallBuilder(config)
		install_builder.buildProjectFile(filename, file, True)

		#
		# Update the filename.
		#
		this.attributes["file"] = file
		
################################################################################
# Represents the project element in the project file.
class ProjectElement(Element):
	
	#---------------------------------------------------------------------------#
	# Initialised the ProjectElement instance.
	def __init__(this, imported = False):
		
		Element.__init__(this, "project")
		
		this.imported = imported
		
	#---------------------------------------------------------------------------#
	# Returns the project edition.
	def getEdition(this):
		return this.getAttribute("edition")
		
	#---------------------------------------------------------------------------#
	# Returns the project name.
	def getName(this):
		return this.getAttribute("name")
		
	#---------------------------------------------------------------------------#
	# Return the project version.
	def getVersion(this):
		return this.getAttribute("version")
	
	#---------------------------------------------------------------------------#
	# Sets the project edition.
	def setEdition(this, edition):
		this.setAttribute("edition", edition)
		
	#---------------------------------------------------------------------------#
	# Sets the project name.
	def setName(this, name):
		this.setAttribute("name", name)
		
	#---------------------------------------------------------------------------#
	# Sets the project version.
	def setVersion(this, version):
		this.setAttribute("version", version)
		
	#---------------------------------------------------------------------------#
	# Writes the contents of the Element instance to an XML element. The edition
	# key is passed through to allow for actions to be excluded from the edition
	# build.
	def toXmlElement(this, edition):
		
		if (this.imported):
			this.attributes = {}
			
		return Element.toXmlElement(this, edition);

################################################################################
# Provides an exception raised by the ProjectElement should an exception occur.
class ProjectElementException(ElementException):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg = None):
		
		ElementException.__init__(this)
		
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		
		return str(this.msg)		

################################################################################
# Represents the SQL element in the project file.
class SqlElement(Element):

	#---------------------------------------------------------------------------#
	# Initialised the SqlElement instance.
	def __init__(this):
		
		Element.__init__(this, "sql")

	#---------------------------------------------------------------------------#
	# Reads the contents of the XML element into the Element instance.
	def fromXmlElement(this, reader, xml_element):
		
		xml_attribute_map = xml_element.attributes

		for i in range(xml_attribute_map.length):
			
			xml_attribute = xml_attribute_map.item(i)
			
			this.setAttribute(xml_attribute.nodeName, xml_attribute.nodeValue)
					
		for xml_child_element in xml_element.childNodes:			
			
			if (xml_child_element.nodeType == xml.dom.minidom.Node.TEXT_NODE):
	
				if (len(xml_child_element.nodeValue.strip()) > 0):				
					this.text = xml_child_element.nodeValue.strip()
			
			if (xml_child_element.nodeType == xml.dom.minidom.Node.ELEMENT_NODE):
				
				element = None
				
				if (xml_child_element.nodeName.lower() == "registry"):
					element = RegistryElement()
				elif (xml_child_element.nodeName.lower() == "transaction"):
					element = TransactionElement()
				else:
					element = Element(xml_child_element.nodeName)
					
				element.fromXmlElement(reader, xml_child_element)
				
				this.addElement(element)

################################################################################
# Provides an exception raised by the SqlElement should an exception occur.
class SqlElementException(ElementException):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg = None):
		
		ElementException.__init__(this)
		
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		
		return str(this.msg)	

################################################################################
# Represents a FileSet which contains include and exclude patterns.
class FileSet:
	
	#---------------------------------------------------------------------------#
	# Initializes a FileSet instance.
	def __init__(this):
		
		this.dir = None
		this.base_dir = None
		
		this.includes = []
		this.excludes = []
		
	#---------------------------------------------------------------------------#
	# Returns a string representation of the object.
	def __str__(this):
		s = ""
		if(len(this.includes) == 0):
			return s

		for item in this.includes:
			s = s + item + ","  
		
		return s[:-1]	
	
	#---------------------------------------------------------------------------#
	# Adds an exclude pattern.
	def addExclude(this, exclude):
		this.excludes.append(exclude)
	
	#---------------------------------------------------------------------------#
	# Adds and include pattern.
	def addInclude(this, include):
		this.includes.append(include)
		
	#---------------------------------------------------------------------------#
	# Returns the base directory.
	def getBaseDir(this):
		return this.base_dir	
	
	#---------------------------------------------------------------------------#
	# Returns the base directory, as it appears in the XML.
	def getDir(this):
		return this.dir

	#---------------------------------------------------------------------------#
	# Returns the exclude patterns.
	def getExcludes(this):
		return this.excludes

	#---------------------------------------------------------------------------#
	# Return the include patterns.
	def getIncludes(this):
		return this.includes
		
	#---------------------------------------------------------------------------#
	# Returns a DirectoryScanner configured for the FileSet instance's include
	# and exclude patterns.
	def getDirectoryScanner(this):
		
		if (this.containsProperty(this.base_dir)):
			return None
		
		scanner = DirectoryScanner(this.base_dir)
		
		scanner.setIncludes(this.includes)
		scanner.setExcludes(this.excludes)
		
		scanner.scan()
		
		return scanner
		
	#---------------------------------------------------------------------------#
	# Sets the base directory.
	def setBaseDir(this, base_dir):
		this.base_dir = base_dir
		
	#---------------------------------------------------------------------------#
	# Sets the base directory, as it appears in the XML.
	def setDir(this, dir):
		this.dir = dir
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the path contains a property.
	def containsProperty(this, path):
		return re.compile(".*\\$\\{.*?\\}.*").match(path) is not None

################################################################################
# Represents a FilterSet which contains filter patterns.
class FilterSet:
	
	#---------------------------------------------------------------------------#
	# Initializes a FilterSet instance.
	def __init__(this):
		
		this.filters = []
		
	#---------------------------------------------------------------------------#
	# Returns a string representation of the object.
	def __str__(this):
		return this.filters
	
	#---------------------------------------------------------------------------#
	# Adds a filter.
	def addFilter(this, filter):
		this.filters.append(filter)
	
	#---------------------------------------------------------------------------#
	# Returns the filters.
	def getFilters(this):
		return this.filters

################################################################################
# Represents a Filter which contains token / value pairs.
class Filter:
	
	#---------------------------------------------------------------------------#
	# Initializes a Filter instance.
	def __init__(this):
		
		this.token = None
		this.value = None
		
	#---------------------------------------------------------------------------#
	# Gets the token for this filter.
	def getToken(this):
		return this.token
		
	#---------------------------------------------------------------------------#
	# Sets the token for this filter.
	def setToken(this, token):
		this.token = token

	#---------------------------------------------------------------------------#
	# Sets the value for this filter.
	def getValue(this):
		return this.value
	
	#---------------------------------------------------------------------------#
	# Sets the value for this filter.
	def setValue(this, value):
		this.value = value

################################################################################
# Represents a Registry attribute.
class RegistryElement(Element):
	
	#---------------------------------------------------------------------------#
	# Initialised the SqlElement instance.
	def __init__(this):
		
		Element.__init__(this, "registry")
		
		this.file_elements = []
		
	#---------------------------------------------------------------------------#
	# Overrides the Element#addElement(element)
	def addElement(this, element):
		
		this.elements.append(element)

		if (element.getName() == "script"):
			this.file_elements.append(element)

	#---------------------------------------------------------------------------#
	# Reads the contents of the XML element into the Element instance.
	def fromXmlElement(this, reader, xml_element):

		this.setReader(reader)
		
		xml_attribute_map = xml_element.attributes

		for i in range(xml_attribute_map.length):
			
			xml_attribute = xml_attribute_map.item(i)
			
			this.setAttribute(xml_attribute.nodeName, xml_attribute.nodeValue)
					
		for xml_child_element in xml_element.childNodes:			
			
			if (xml_child_element.nodeType == xml.dom.minidom.Node.TEXT_NODE):
	
				if (len(xml_child_element.nodeValue.strip()) > 0):				
					this.text = xml_child_element.nodeValue.strip()
			
			if (xml_child_element.nodeType == xml.dom.minidom.Node.ELEMENT_NODE):
				
				element = None
				
				if (xml_child_element.nodeName.lower() == "script"):
					element = ScriptElement()
				else:
					element = Element(xml_child_element.nodeName)
					
				element.fromXmlElement(reader, xml_child_element)
				
				this.addElement(element)			
			
################################################################################
class ScriptElement(Element):

	#---------------------------------------------------------------------------#
	# Initialised the Script instance.
	def __init__(this):
		
		Element.__init__(this, "script")
		
		this.file_attributes_map = {}

	#---------------------------------------------------------------------------#
	# Overrides the Element#setAttribute(name, value)
	def setAttribute(this, name, value):
		if (name == "file"):
			this.file_attributes_map["file"] = value
				
		Element.setAttribute(this, name, value)

	#---------------------------------------------------------------------------#
	# Overrides the Element#build(config) method to ensure that the copy element
	# is built correctly.
	def build(this, config, edition):
		
		#
		# create the output directory
		#
		destination_dir = this.sh.joinPaths(config["OutputDir"], "sql")
		this.sh.makeAllDirs(destination_dir)
		
		#
		# get all the desired file tags
		#
		attribute_names = this.file_attributes_map.keys()
		
		#
		# get all the desired file tags
		#
		for attribute_name in attribute_names:
			
			if (this.startsWithProperty(this.attributes[attribute_name])):
				continue
			
			pattern = this.resolveFile(
				this.getReader().getFilename(),
				this.attributes[attribute_name])
			
			source_file = this.sh.splitPath(pattern)[1]
			
			#
			# resolve any wildcards if necessary
			#
			pattern_matches = glob.glob(pattern);
			
			if (len(pattern_matches) == 0):
				raise RealtimeAppInstallBuilderException(
				"No files could be matched for the pattern \"" + 
					pattern + "\".")
			
			for filename in pattern_matches:
			
				file = this.sh.splitPath(filename)[1]
				source_dir = this.sh.splitPath(filename)[0]

				this.sh.copyFile(filename, destination_dir, True)
				
			#
			# update the filename
			#
			this.attributes[attribute_name] = this.sh.joinPaths(
				"..", 
				"sql", 
				source_file)
			
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the path starts with a property.
	def startsWithProperty(this, path):
		return re.compile("\\$\\{.*?\\}").match(this.tokenizePath(path)[0]) is not None
	
	#---------------------------------------------------------------------------#
	# Splits the specified path into a list of tokens, separating it on the
	# file separator.
	def tokenizePath(this, path):
		return path.split('\\')
			
################################################################################
# Represents a Transaction attribute.
class TransactionElement(Element):
	
	#---------------------------------------------------------------------------#
	# Initialised the Transaction instance.
	def __init__(this):
		
		Element.__init__(this, "transaction")
		
		this.file_attributes_map = {}
		
	#---------------------------------------------------------------------------#
	# Overrides the Element#setAttribute(name, value)
	def setAttribute(this, name, value):
		if (name == "file"):
			this.file_attributes_map["file"] = value
				
		Element.setAttribute(this, name, value)
	
	#---------------------------------------------------------------------------#
	# Overrides the Element#build(config) method to ensure that the copy element
	# is built correctly.
	def build(this, config, edition):
		
		#
		# create the output directory
		#
		destination_dir = this.sh.joinPaths(config["OutputDir"], "sql")
		this.sh.makeAllDirs(destination_dir)
		
		#
		# get all the desired file tags
		#
		attribute_names = this.file_attributes_map.keys()
		
		for attribute_name in attribute_names:

			pattern = this.resolveFile(
				this.getReader().getFilename(),
				this.attributes[attribute_name])
			
			source_file = this.sh.splitPath(pattern)[1]
			
			#
			# resolve any wildcards if necessary
			#
			pattern_matches = glob.glob(pattern);
			
			if (len(pattern_matches) == 0):
				raise RealtimeAppInstallBuilderException(
				"No files could be matched for the pattern \"" + 
					pattern + "\".")
			
			for filename in pattern_matches:
			
				file = this.sh.splitPath(filename)[1]
				source_dir = this.sh.splitPath(filename)[0]

				this.sh.copyFile(filename, destination_dir, True)

			#
			# update the filename
			#
			this.attributes[attribute_name] = this.sh.joinPaths("..", "sql", source_file)

################################################################################
# Allows for a directory to be scanned for files based on preset criteria.
class DirectoryScanner:
	
	#---------------------------------------------------------------------------#
	# Initializes the DirectoryScanner instance with the specified base 
	# directory.
	def __init__(this, base_dir, case_sensitive = False):
		
		this.sh = Shell.Shell()
		
		this.base_dir = base_dir
		
		this.case_sensitive = case_sensitive
		
		this.includes = []
		this.excludes = []
		
		this.include_patterns = []
		this.exclude_patterns = []
		
		this.include_non_patterns = []
		this.exclude_non_patterns = []
		
		this.non_patterns_initialized = False
		
		this.included_files = []
		this.excluded_files = []
		this.deselected_files = []
		this.not_included_files = []
		
		this.included_dirs = []
		this.excluded_dirs = []
		this.deselected_dirs = []
		this.not_included_dirs = []
		
		this.scanned_dirs = []
		
	#---------------------------------------------------------------------------#
	# Checks each of the include patterns in order to avoid scanning the entire 
	# base directory.
	def checkIncludePatterns(this):
		
		roots = {}
		
		for include in this.includes:
			roots[this.rtrimWildcards(include)] = include
			
		if (roots.has_key("")):
			
			this.scanDir(this.base_dir, "", True)
		
		else:
			
			cononical_base = this.sh.realPath(this.base_dir)
			
			for current_root in roots.keys():
				
				original_root = roots[current_root]
				
				root_file = this.sh.joinPaths(this.base_dir, current_root)
				
				if (this.sh.exists(root_file)):
					
					cononical_file = this.sh.realPath(root_file)
					
					path = this.removeLeadingPath(cononical_base, cononical_file)
					
					if (not (path == current_root)):
						root_file = this.findFile(
							this.base_dir, 
							this.tokenizePath(current_root))
						
						if (root_file is not None):
							current_root = this.removeLeadingPath(
								this.base_dir, 
								root_file)
						
				if ((root_file is None) or (not this.sh.exists(root_file)) and this.isCaseSensitive()):
					
					file = this.findFile(
						this.base_dir, 
						this.tokenizePath(current_root))
						
					if ((file is not None) and this.sh.exists(file)):
						current_root = this.removeLeadingPath(this.base_dir, file)
						root_file = file
				
				if ((root_file is not None) and this.sh.exists(root_file)):
					
					if (this.sh.isDir(root_file)):
						if (this.isIncluded(current_root) and (len(current_root) > 0)):
							this.processIncludedDir(current_root, root_file, True)
						else:
							if (len(current_root) > 0):
								if (not current_root.endswith("\\")):
									current_root += "\\"
								this.scanDir(root_file, current_root, True)
								
					else:		
						
						included = False
						
						if (this.isCaseSensitive()):
							included = (original_root == current_root)
						else:
							included = (original_root.lower() == current_root.lower())
						
						if (included):
							this.processIncludedFile(current_root, root_file)
						
	#---------------------------------------------------------------------------#
	# Clears the instanal file and directory cache.
	def clearCache(this):
		
		this.include_non_patterns = []
		this.exclude_non_patterns = []
		
		this.include_patterns = []
		this.exclude_patterns = []
		
		this.non_patterns_initialized = False
		
	#---------------------------------------------------------------------------#
	# Clears any previous scan results.
	def clearResults(this):
		
		this.included_files = []		
		this.excluded_files = []
		this.deselected_files = []
		this.not_included_files = []
		
		this.included_dirs = []
		this.excluded_dirs = []
		this.deselected_dirs = []
		this.not_included_dirs = []
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether all files in the specified directory
	# should be excluded.
	def contentsExclude(this, path):
		
		if (not path.endswith("\\")):
			path += "\\"
			
		for exclude in this.excludes:
			
			path_matched = this.matchPattern(exclude[:-2], path)
				
			if (exclude.endswith("**") and path_matched):
				return True
		
		return False
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified name matches the start of
	# at least one include pattern.
	def couldInclude(this, name):
		
		for include in this.includes:
			
			if (this.matchPatternStart(include, name) and this.overridesExcludes(include, name) and this.isDeeper(include, name)):
				return True
				
		return False
		
	#---------------------------------------------------------------------------#
	# Traverses the file system from the specified base directory to find a
	# file that matches the list of paths.
	def findFile(this, base_dir, paths):
		
		if (len(paths) == 0):
			return base_dir;
		
		if (not this.sh.isDir(base_dir)):
			return None
		
		files = find.find("*", base_dir)
		
		if (files is None):
			raise DirectoryScannerException(
				"An error occurred while scanning the directory \"" + 
					base_dir + "\".")
		
		current_path = paths[0]
		
		for file in files:
			
			file = this.sh.splitPath(file)[1]
			
			if (this.isCaseSensitive()):
				
				if (file == current_path):
					return this.findFile(
						this.sh.joinPaths(base_dir, file), 
						paths)
			else:
				
				if (file.lower() == current_path.lower()):
					return this.findFile(
						this.sh.joinPaths(base_dir, file), 
						paths)
		
		return None
		
	#---------------------------------------------------------------------------#
	# Returns the base directory.
	def getBaseDir(this):
		return this.base_dir
		
	#---------------------------------------------------------------------------#
	# Returns the names of directories, relative to the base directory, which 
	# match at least one of the include patterns.
	def getIncludedDirs(this):
		return this.included_dirs
		
	#---------------------------------------------------------------------------#
	# Returns the names of files, relative to the base directory, which 
	# match at least one of the include patterns.
	def getIncludedFiles(this):
		return this.included_files
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified path has been scanned.
	def hasBeenScanned(this, path):
		
		if (path in this.scanned_dirs):
			return True
		
		this.scanned_dirs.append(path)
		
		return False
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified pattern string contains
	# wildcards.
	def hasWildcards(this, pattern):		
		return (('*' in pattern) or ('?' in pattern))
		
	#---------------------------------------------------------------------------#
	# Adds all non-patterns, i.e. patterns that do not contain wildcards, to the
	# specified non-pattern set.
	def initNonPatternSet(this, non_pattern_set, patterns):
		
		pattern_list = []
		
		for pattern in patterns:
			if (this.hasWildcards(pattern)):
				pattern_list.append(pattern)
			else:
				if (this.isCaseSensitive()):
					non_pattern_set.append(pattern.lower())
				else:
					non_pattern_set.append(pattern)

		if (len(non_pattern_set) == 0):
			return patterns
			
		return pattern_list
			
	#---------------------------------------------------------------------------#
	# Initializes the non-patterns and ensures that the patterns and
	# non-patterns have been properly divided.
	def initNonPatternSets(this):
		if (this.non_patterns_initialized):
			return
			
		this.include_patterns = this.initNonPatternSet(
			this.include_non_patterns, 
			this.includes)
		
		this.exclude_patterns = this.initNonPatternSet(
			this.exclude_non_patterns, 
			this.excludes)
			
		this.non_patterns_initialized = True
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the DirectoryScanner is case-sensitive.
	def isCaseSensitive(this):
		return this.case_sensitive
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the pattern specified files deeper than
	# the level of the specified file.	
	def isDeeper(this, pattern, path):
		
		pattern_tokens = this.tokenizePath(pattern)
		path_tokens = this.tokenizePath(path)
		
		return (("**" in pattern) or (len(pattern_tokens) > len(path_tokens)))
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified name matches at least one
	# exclude pattern.
	def isExcluded(this, name):
		
		this.initNonPatternSets()
		
		if (not this.isCaseSensitive()):
			name = name.lower()
			
		if (name in this.exclude_non_patterns):
			return True
			
		for pattern in this.exclude_patterns:
			if (this.matchPattern(pattern, name)):
				return True
		
		return False
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified name matches at least one
	# include pattern.
	def isIncluded(this, name):
		
		this.initNonPatternSets()
		
		if (not this.isCaseSensitive()):
			name = name.lower()
			
		if (name in this.include_non_patterns):
			return True
			
		for pattern in this.include_patterns:
			if (this.matchPattern(pattern, name)):
				return True
		
		return False
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the file should be selected.
	def isSelected(this, name, base_dir):
		return True
			
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified pattern matches the 
	# specified path.
	def matchPattern(this, pattern, path):
		
		pattern_start_index = 0
		pattern_end_index = len(pattern) - 1
		
		path_start_index = 0
		path_end_index = len(path) - 1
		
		contains_asterix = False
		
		for character in pattern:
			
			if (character == '*'):
				contains_asterix = True
				break	
				
		if (not contains_asterix):

			if (pattern_end_index != path_end_index):
				return False
			
			for i in range(pattern_end_index + 1):
				
				character = pattern[i]
				
				if (character != '?'):
					
					if (this.isCaseSensitive() and (character != path[i])):
						return False
						
					if ((not this.isCaseSensitive()) and (character.lower() != path[i].lower())):
						return False
						
			return True
			
		if (pattern_end_index == 0):
			return True
			
		character = pattern[pattern_start_index]
			
		while ((character != '*') and (path_start_index <= path_end_index)):
			
			if (character != '?'):
			
				if (this.isCaseSensitive() and (character != path[path_start_index])):
					return False
				
				if ((not this.isCaseSensitive() and	(character.lower() != path[path_start_index].lower()))):
					return False
			
			pattern_start_index += 1
			path_start_index += 1
			
			character = pattern[pattern_start_index]	
		
		if (path_start_index > path_end_index):
			
			for i in range(pattern_start_index, pattern_end_index + 1):
				
				if (pattern[i] != '*'):
					return False
			
			return True

		character = pattern[pattern_end_index]

		while ((character != '*') and (path_start_index <= path_end_index)):
			
			if (character != '?'):

				if (this.isCaseSensitive() and (character != path[path_end_index])):
					return False
				
				if ((not this.isCaseSensitive()) and (character.lower() != path[path_end_index].lower())):
					return False
			
			pattern_end_index -= 1
			path_end_index -= 1
			
			character = pattern[pattern_end_index]
			
		if (path_start_index > path_end_index):
		
			for i in range(pattern_start_index, pattern_end_index + 1):
				
				if (pattern[i] != '*'):
					return False
			
			return True
		
		while ((pattern_start_index != pattern_end_index) and (path_start_index != path_end_index)):
			
			pattern_index = -1
			
			for i in range(pattern_start_index + 1, pattern_end_index + 1):

				if (pattern[i] == '*'):
					pattern_index = i
					break
			
			if (pattern_index == pattern_start_index + 1):
				pattern_start_index += 1
				continue
			
			pattern_length = (pattern_index - pattern_start_index - 1)
			path_length = (path_end_index - path_start_index + 1)
			
			found_index = -1
			
			for i in range(path_length - pattern_length + 1):
				
				for j in range(pattern_length + 1):

					character = pattern[pattern_start_index + j + 1]
					
					if (character != '?'):
						
						if (this.isCaseSensitive() and (character != path[path_start_index + i + j])):
							break

						if ((not this.isCaseSensitive()) and (character.lower() != path[path_start_index + i + j].lower())):
							break
				
				found_index = path_start_index + i
				break
			
			if (found_index == -1):
				return False
			
			pattern_start_index = pattern_index
			path_start_index = found_index + pattern_length
		
		for i in range(pattern_start_index, pattern_end_index + 1):
			if (pattern[i] != '*'):
				return False
		
		return True
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified pattern matches the start
	# of the specified path.
	def matchPatternStart(this, pattern, path):
		
		if (path.startswith("\\") != pattern.startswith("\\")):
			return False
			
		pattern_dirs = this.tokenizePath(pattern)
		path_dirs = this.tokenizePath(path)
		
		pattern_start_index = 0
		pattern_end_index = len(pattern_dirs) - 1
		
		path_start_index = 0
		path_end_index = len(path_dirs) - 1
		
		while ((pattern_start_index <= pattern_end_index) and (path_start_index <= path_end_index)):

			pattern_dir = pattern_dirs[pattern_start_index]
			
			if (pattern_dir == "**"):
				break;
			
			if (not this.matchPattern(pattern_dir, path_dirs[path_start_index])):
				return False
			
			pattern_start_index += 1
			path_start_index += 1
		
		if (path_start_index > path_end_index):
			return True
		elif (pattern_start_index > pattern_end_index):
			return False

		return True
		
	#---------------------------------------------------------------------------#
	# Normalized the specified pattern by replacing all '/' and '\' characters
	# with the operating system separator.
	def normalizePattern(this, pattern):
		
		pattern = pattern.replace('/', '\\')
		
		if (pattern.endswith('\\')):
			pattern += "**"
			
		return pattern
		
	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified include pattern is
	# "more powerful" than all excludes.
	def overridesExcludes(this, pattern, name):
		
		desired_exclude = name + "\\**"
		
		for exclude in this.excludes:
			if (exclude == desired_exclude):
				return False
				
		return True
		
	#---------------------------------------------------------------------------#
	# Processes an included directory.
	def processIncludedDir(this, name, file, fast_scan):
		
		if ((name in this.included_dirs) or (name in this.excluded_dirs) or (name in this.deselected_dirs)):
			return
		
		if (this.isExcluded(name)):
			this.excluded_dirs.append(name)
		elif (this.isSelected(name, file)):
			this.included_dirs.append(name)
			included = True
		else:
			this.deselected_dirs.append(name)
			
		if (fast_scan and this.couldInclude(name) and (not this.contentsExclude(name))):
			this.scanDir(file, name + "\\", fast_scan);
			
	#---------------------------------------------------------------------------#
	# Processes and included file.
	def processIncludedFile(this, name, file):
		
		if ((name in this.included_files) or (name in this.excluded_files) or (name in this.deselected_files)):
			return
			
		if (this.isExcluded(name)):
			this.excluded_files.append(name)
		elif (this.isSelected(name, file)):
			this.included_files.append(name)
			included = True
		else:
			this.deselected_files.append(name)
		
	#---------------------------------------------------------------------------#
	# Removes the specified leading path from the specified path.
	def removeLeadingPath(this, leading_path, path):
		
		leading_pathname = this.sh.normPath(this.sh.absPath(leading_path))
		
		pathname = this.sh.normPath(this.sh.absPath(path))
		
		if (leading_pathname == pathname):
			return ""
			
		if (not leading_pathname.endswith("\\")):
			leading_pathname += "\\"
		
		if (pathname.startswith(leading_pathname)):
			return pathname[len(leading_pathname):]
	
		return pathname
		
	#---------------------------------------------------------------------------#
	# Removes all wildcard tokens from the right of the specified pattern.
	def rtrimWildcards(this, pattern):
		
		tokens = this.tokenizePath(pattern);
		
		buffer = ""
		
		for i in range(len(tokens)):
			
			if (this.hasWildcards(tokens[i])):
				break
				
			if (i > 0):
				buffer += "\\"
				
			buffer += tokens[i]
		
		return buffer
		
	#---------------------------------------------------------------------------#
	# Scans the specified base directory for files included in the preset 
	# criteria.
	def scan(this):
		
		this.clearResults()
		
		no_includes = (len(this.includes) == 0)
		
		if (no_includes):
			this.includes = ["**"]
			
		if (this.base_dir is None):
			raise DirectoryScannerException(
				"No base directory has been specified.")
				
		if (not this.sh.exists(this.base_dir)):
			raise DirectoryScannerException(
				"The specified base directory \"" + this.base_dir +
					"\" does not exist.")

		if (not this.sh.isDir(this.base_dir)):
			raise DirectoryScannerException(
				"The specified base directory \"" + this.base_dir +
					"\" does not a directory.")
					
		if (this.isIncluded("")):
			if (not this.isExcluded("")):
				if (this.isSelected("", this.base_dir)):
					this.included_dirs.append("")
				else:
					this.deselected_dirs.append("")
			else:
				this.excluded_dirs.append("")
		else:
			this.not_included_dirs.append("")
			
		this.checkIncludePatterns()
		
		this.clearCache()
		
		if (no_includes):
			this.includes = []
			
	#---------------------------------------------------------------------------#
	# Scan the specified directory for files and directories. 
	def scanDir(this, dir, path, fast_scan):
		
		if (fast_scan and this.hasBeenScanned(path)):
			return
			
		file_list = find.find("*", dir)
		
		if (file_list is None):
			raise DirectoryScannerException(
				"Error occurred while scanning the directory \"" + dir + "\".")
		
		for filename in file_list:
			
			filename = path + this.sh.splitPath(filename)[1]
			
			file = this.sh.joinPaths(dir, this.sh.splitPath(filename)[1])
			
			if (this.sh.isDir(file)):
			
				if (this.isIncluded(filename)):
			
					this.processIncludedDir(filename, file, fast_scan)
			
				else:
			
					this.not_included_dirs.append(filename)
					
					if (fast_scan and this.couldInclude(path)):
						this.scanDir(file, filename + "\\", fast_scan)
					
				if (not fast_scan):
					this.scanDir(file, filename + "\\", fast_scan)
			
			elif (this.sh.isFile(file)):
				
				if (this.isIncluded(filename)):
					this.processIncludedFile(filename, file)
				else:
					this.not_included_files.append(filename)
					
	#---------------------------------------------------------------------------#
	# Sets the base directory.
	def setBaseDir(this, base_dir):
		this.base_dir = base_dir				
					
	#---------------------------------------------------------------------------#
	# Sets a value indicating whether the scanner is case-sensitive.
	def setCaseSensitive(this, case_sensitive):
		this.case_sensitive = case_sensitive				
					
	#---------------------------------------------------------------------------#
	# Sets the list of excluded patterns to use.
	def setExcludes(this, excludes):
		
		if (excludes is None):
			this.excludes = []
		
		for exclude in excludes:
			this.excludes.append(this.normalizePattern(exclude))
		
	#---------------------------------------------------------------------------#
	# Set the list of include patterns to use.
	def setIncludes(this, includes):
		
		if (includes is None):
			this.includes = []
		
		for include in includes:
			this.includes.append(this.normalizePattern(include))
		
	#---------------------------------------------------------------------------#
	# Splits the specified path into a list of tokens, separating it on the
	# file separator.
	def tokenizePath(this, path):
		return path.split('\\')
	
################################################################################
# Provides an exception raised by the DirectoryScanner should an exception 
# occur.
class DirectoryScannerException(Exception):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg = None):
		
		Exception.__init__(this)
		
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		
		return str(this.msg)	
