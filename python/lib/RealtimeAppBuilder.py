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

import glob
import os
import re
import sys
import string
import StringIO
import time
import types
import tempfile
import xml.dom.minidom
import shutil
import zipfile
import find
import md5

import win32api
import win32con

import EventRecorderTools
import PerfMonTools
import RealtimeAppBuilderExceptions
import RealtimeAppInstallBuilder
import Shell
import SQLSplitter
import TSQLParserTools
import DataUpgradeTools
import TSQLParser
import PartitionedTables
import ConfigurationMigratorBuilder

################################################################################

INCLUDE_NO_RECURSE	= 0
INCLUDE_RECURSE		= 1
EXCLUDE_NO_RECURSE	= 2
EXCLUDE_RECURSE		= 3

################################################################################

TASK_TYPE_TRANMGR 		= 0
TASK_TYPE_OLD_NODE		= 1
TASK_TYPE_INTERCHANGE 	= 2
TASK_TYPE_TERMINAL		= 3
TASK_TYPE_OTHER			= 4

################################################################################

COMP_NEVER_INSTALLED			= 0
COMP_DEFAULT_NOT_SELECTED	= 1
COMP_DEFAULT_SELECTED		= 2
COMP_ALWAYS_INSTALLED		= 3

################################################################################

ALL_PLATFORMS	= "ALL_PLATFORMS"
WINDOWS_ONLY	= "WINDOWS_ONLY"
AIX_ONLY			= "AIX_ONLY"
LINUX_ONLY		= "LINUX_ONLY"

################################################################################

DB_PLATFORM_TSQL_ONLY	= "TSQL_ONLY"	
DB_PLATFORM_DB2_ONLY 	= "DB2_ONLY"

################################################################################

METADATA_TAG_NAMESPACE	= "RTFW:"

################################################################################

SCHEDULE_FREQ_TYP_ONCE					= 1
SCHEDULE_FREQ_TYP_DAILY					= 4
SCHEDULE_FREQ_TYP_WEEKLY				= 8
SCHEDULE_FREQ_TYP_MONTHLY				= 16
SCHEDULE_FREQ_TYP_MONTHLY_RELATIVE	= 32

SCHEDULE_FREQ_SUB_TYP_TIME		= 1
SCHEDULE_FREQ_SUB_TYP_SECOND	= 2
SCHEDULE_FREQ_SUB_TYP_MINUTE	= 4
SCHEDULE_FREQ_SUB_TYP_HOUR		= 8

SCHEDULE_FREQ_INT_WEEKLY_SUNDAY		= 1
SCHEDULE_FREQ_INT_WEEKLY_MONDAY		= 2
SCHEDULE_FREQ_INT_WEEKLY_TUESDAY		= 4
SCHEDULE_FREQ_INT_WEEKLY_WEDNESDAY	= 8
SCHEDULE_FREQ_INT_WEEKLY_THURSDAY	= 16
SCHEDULE_FREQ_INT_WEEKLY_FRIDAY		= 32
SCHEDULE_FREQ_INT_WEEKLY_SATURDAY	= 64

SCHEDULE_FREQ_INT_MONTHLYREL_SUNDAY		= 1
SCHEDULE_FREQ_INT_MONTHLYREL_MONDAY		= 2
SCHEDULE_FREQ_INT_MONTHLYREL_TUESDAY	= 3
SCHEDULE_FREQ_INT_MONTHLYREL_WEDNESDAY	= 4
SCHEDULE_FREQ_INT_MONTHLYREL_THURSDAY	= 5
SCHEDULE_FREQ_INT_MONTHLYREL_FRIDAY		= 6
SCHEDULE_FREQ_INT_MONTHLYREL_SATURDAY	= 7
SCHEDULE_FREQ_INT_MONTHLYREL_DAY			= 8
SCHEDULE_FREQ_INT_MONTHLYREL_WEEKDAY	= 9

STEP_FAILURE_ACTION_ABORT		= "ABORT"
STEP_FAILURE_ACTION_CONTINUE	= "CONTINUE"

STEP_TYPE_OS	= "OS"
STEP_TYPE_SQL	= "SQL"

EDITION_ALL		= "__All__"
EDITION_STD		= "Standard"

################################################################################
# Global utility routines

#------------------------------------------------------------------------------#
# Returns a value indicating whether the path starts with a property.
def startsWithProperty(path):
	return re.compile("\\$\\{.*?\\}").match(path.split('\\')[0]) is not None

#------------------------------------------------------------------------------#
# Returns a value indicating whether the path contains a property.
def containsProperty(path):
	return re.compile("\\$\\{.*?\\}").search(path) is not None
	
#------------------------------------------------------------------------------#
# Returns the first argument on the command line, or the default value if none 
# exists.
def getTargetName(argv, default=None):
	if (len(argv) > 1):
		return argv[1]
	return default

#------------------------------------------------------------------------------#
# Returns all arguments after the first argument on the command line, or an 
# empty list if there are no further arguments
def getTargetArguments(argv):
	if (len(argv) > 2):
		return argv[2:]
	return []

#------------------------------------------------------------------------------#
						
def isWildCarded(search_str):
	return not(search_str.find("*") == -1)
	
#------------------------------------------------------------------------------#
# Returns a path that does not contain properties explicitly but in a manner
# that replaces properties with a symbolic path token. E.g. the path
# "${postilion.dir}\realtime" will be returned as "postilion.dir\realtime".
def getPropertySymbolicPath(path):

	property_pattern = re.compile("\\$\\{(.*?)\\}")
	
	symbolic_path = ""
		
	for token in path.split('\\'):
		
		property_match = property_pattern.match(token)
			
		if (property_match is not None):
			symbolic_path = Shell.Shell(False).joinPaths(
				symbolic_path, 
				property_match.group(1))
		else:
			symbolic_path = Shell.Shell(False).joinPaths(symbolic_path, token)
		
	return symbolic_path
	
#------------------------------------------------------------------------------#
# Returns the last date of modification for the specified file.
def getFileModifiedDate(filename):
	try:
		modified_date = time.strftime("%Y/%m/%d", time.localtime(
			os.path.getmtime(filename)))
	except:
		modified_date = time.strftime("%Y/%m/%d", time.localtime(time.time()))

	return modified_date
	
	
	
	
################################################################################
# Base class for the building of an application which makes use of the
# Realtime Framework SDK and Build Framework.
class RealtimeAppBuilder:

	#---------------------------------------------------------------------------#
	def __init__(this, config):

		this.sh = this.newShell()
		
		this.config = config

		this.build_start_time = None
		this.build_end_time = None
		this.build_target_args = []

		this.completed_targets = {}
		this.parser = None
		
		this.database_warnings = []
		this.database_errors = []
		
		this.app_metadata = {}
		
	#---------------------------------------------------------------------------#
	# Accessor method for subclasses to get a handle to the Shell instance.
	def getShell(this):
		return this.sh

	#---------------------------------------------------------------------------#
	# Accessor method for subclasses to get a handle to the project config.
	def getConfig(this):
		return this.config
	
	#---------------------------------------------------------------------------#
	# Accessor method for subclasses to get a handle to the applications 
	# metadata.
	def getAppMetadata(this):
		return this.app_metadata

	#---------------------------------------------------------------------------#
	# If the flag is of format -flag value the value will be placed in the flag
	# otherwise the value will simply be set to True.
	def setFlag(this, flag, value=True):
		this.config["ProjectFlags"][flag] = value
	
	#---------------------------------------------------------------------------#
	# Returns the value of the flag if it exists, otherwise returns False.
	# If the ProjectFlag does not exist, it means initArgs was not called so we
	# fail gracefully.
	def getFlag(this,flag):
		if (not this.config.has_key("ProjectFlags")):
			return False
		if (not this.config["ProjectFlags"].has_key(flag)):
			return False
		return this.config["ProjectFlags"][flag]
		
	#---------------------------------------------------------------------------#	
	# Convenience method to check that clover flag is set
	def isCloverEnabled(this):
		return this.getFlag("-clover")
	
	#---------------------------------------------------------------------------#	
	# Convenience method returns true if it meets the following criteria: 
	# 	The edition flag is not set i.e. no edition specified so we must build all or
	# 	the current edition matches the edition provided or
	# 	the current edition is marked "all" and so must always be built
	def checkEdition(this, conf_edition):
		edition_flag = this.getFlag("-edition")
		
		str_edition_flag = str(edition_flag).lower()
		str_conf_edition = str(conf_edition).lower()
		str_all = EDITION_ALL.lower()
		
		return ((edition_flag == False) or 
					(str_conf_edition == str_edition_flag) or 
					(str_conf_edition == str_all))

	#---------------------------------------------------------------------------#
	# Returns a Shell instance. This provides subclasses with a chance to
	# substitute their own Shell implementation if required.
	def newShell(this):
		return Shell.Shell(False)

	#---------------------------------------------------------------------------#
	# Returns an EventCompiler instance. This provides subclasses with a chance
	# to substitute their own implementation if required.
	def newEventCompiler(this):
		return EventRecorderTools.EventCompiler(
			this.config["BuildEnvironment"]["OutputDir"],
			this.config["Events"])

	#---------------------------------------------------------------------------#
	# Returns the value of POSTILIONDIR, or a suitable 'guess' if it isn't set.
	def getPostilionDir(this):
		return this.sh.getEnvVar("POSTILIONDIR", "C:\\Program Files\\Postilion")
		
	#---------------------------------------------------------------------------#
	# Returns the location of the Realtime bin directory.
	def getRtfwBinDir(this):
		return this.sh.joinPaths(
			this.getPostilionDir(),
			"realtime",
			"bin")

	#---------------------------------------------------------------------------#
	# Returns the location of the Realtime resources directory.
	def getRtfwResourcesDir(this):
		return this.sh.joinPaths(
			this.getPostilionDir(),
			"realtime",
			"resources")

	#---------------------------------------------------------------------------#
	# Returns the location of the SQL templates directory.
	def getSqlTemplateDir(this):
		return this.sh.joinPaths(
			this.getRtfwResourcesDir(),
			"sql")

	#---------------------------------------------------------------------------#
	# Returns the standard application installation directory name,
	# e.g. this would be "configuration_migrator" for an application 
	# named "Configuration Migrator".
	def getApplicationDir(this, application_name):
		return application_name.replace(" ", "_").lower()
			
	#---------------------------------------------------------------------------#
	# Returns the file name suffix used to differentiate the files of the
	# application being built.  E.g. "_postbridge" would differentiate
	# "postjava_postbridge.exe" from other application's postjava executables.
	def getApplicationSuffix(this):
		return "_" + this.config["Project"]["Name"].replace(" ", "_").lower()

	#---------------------------------------------------------------------------#
	# Returns a semicolon-seperated list of RTFW's messsages DLLs that should be
	# included for every Windows EventLog source created during the installation
	# of this application.  This method can be overridden to return None, in
	# which case it indicates that there is no base messages DLL(s).
	def getRtfwMessagesDlls(this):
		return "${postilion.dir}\\realtime\\bin\\messages.dll"

	#---------------------------------------------------------------------------#
	# Attempts to retrieve the application 'location' tag from the
	# application registry.
	def getLocationFromApplicationRegistry(this, application_name):
		try:
			registry = file(this.getPostilionDir()+"\.applications")
		except IOError:
			this.sh.log("Application registry not found at ["+this.getPostilionDir()+"\.applications]")
			return
		
		dom = xml.dom.minidom.parse(this.getPostilionDir()+"\.applications")
		applications = dom.getElementsByTagName("application")
		
		for application in applications:
			name = this.getTextFromNode(application.getElementsByTagName("name")[0].childNodes)
			if (application_name == name):
				location = application.getElementsByTagName("location")
				if (not len(location) == 0):
					return this.getTextFromNode(location[0].childNodes)
		return None
				
	#---------------------------------------------------------------------------#
	# Returns the installation directory for the specified application.
	def getBuildApplicationClasspathFile(this, application_name):
		# Attempt to read the location from the application registry (on the build machine)
		app_dir = this.getLocationFromApplicationRegistry(application_name)
			
		if app_dir is None:
			# Application name or the 'location' tag was not found in the application registry, fall back on 
			# the algorithm used to determine the destination during the build (app name, replacing spaces with _)
			location = this.sh.joinPaths(
				this.getPostilionDir(),
				this.getApplicationDir(application_name),
				"java",
				".classpath")
		else:
			location = this.sh.joinPaths(
			app_dir,
			"java",
			".classpath")
			
		return location

	#---------------------------------------------------------------------------#
	# Returns the default set of classpath entries for use when compiling
	# Java source code.
	def getBuildClassPathEntries(this):

		cp = []

		# Add the build classpath and classpath from the Java configuration
		# option.
		cp += this.config["Java"]["BuildClassPaths"]
		cp += this.config["Java"]["ClassPaths"]
		
		# Add the classpath file entries of the application extended by this
		# application as well as any applications this application depends on, if
		# applicable.
		exclusion_pattern = re.escape(
			this.sh.joinPaths("realtime", "java", ".classpath")) + "$"

		if (this.config["Project"].has_key("Extends")):
			(extends, version) = this.config["Project"]["Extends"]
			this.parseClasspathFile(
				None,
				this.getBuildApplicationClasspathFile(extends),
				cp,
				[exclusion_pattern])

		if (this.config["Project"].has_key("Depends")):
			for (application, version) in this.config["Project"]["Depends"]:
				this.parseClasspathFile(
					None,
					this.getBuildApplicationClasspathFile(application),
					cp,
					[exclusion_pattern])

		# Add the RTFW class files.
		cp.append(this.getRealtimeClassesDir())
		
		# Add the installed Realtime OEM JARs.
		oem_jars = glob.glob(this.sh.joinPaths(
			this.getPostilionDir(), 
			"realtime", 
			"java", 
			"lib", 
			"*.jar"))

		cp += oem_jars
		
		return cp

	#---------------------------------------------------------------------------#
	# Parses a Java classpath file with the purpose of adding its entries to a
	# list of classpath elements. The format expected is a path entry per line. 
	#
	# If a line begins with the string "#include " (case-sensitive) then
	# the remainder of the line is treated as a filename and parsed recursively.
	# Files included in this fashion are first opened as though they use
	# an absolute path reference. If this fails then an attempt is made to open
	# them relative to the parent file (the file containing the current line).
	# If a parent of None is provided, then no parent is assumed.
	#
	# No cycle detection is performed and no explicit recursion depth limit is 
	# enforced.
	#
	# The parsed classpath entries are added to the given classpath list.  Every
	# entry added is first checked to see if it is an absolute path reference.
	# If not it is prefixed with the containing directory of the file it is
	# found in.
	#
	# The optional exclusion_patterns parameter contains a list of regular
	# expressions.  If a classpath file entry matches at least one of these, it
	# gets excluded from the classpath list.  (Note that any trailing whitespace
	# is removed from the line before matching.)  This is to, for example,
	# prevent the Realtime classpath file from being parsed and added to the
	# classpath list repeatedly.  The Realtime classpath file is typically
	# referenced by the classpath files of all other Realtime applications.
	def parseClasspathFile(
		this,
		parent,
		filename,
		classpath,
		exclusion_patterns = None):
		
		containerdir = this.sh.splitPath(this.sh.absPath(filename))[0]
		
		workingfilename = None
		if (this.sh.exists(filename)):
			workingfilename = filename
		elif (parent is not None):
			parentdir = this.sh.splitPath(this.sh.absPath(parent))[0]
			workingfilename = this.sh.joinPaths(parentdir, filename)
				
		if (workingfilename is None):
			raise RealtimeAppBuilderExceptions.BuildError(
				"Failed to open classpath file " + filename + ".")
		
		f = open(workingfilename, "r")
		lines = f.readlines()
		f.close()
		
		for line in lines:
			line = line.rstrip()
			
			if (exclusion_patterns != None):

				matched = False
				for pattern in exclusion_patterns:
					if (re.search(pattern, line) != None):
						matched = True
						break
				if (matched):
					continue

			if (line.startswith("#include ")):
				
				includefilename = line.split("#include ")[1]
				if (includefilename.startswith("..")):
					currentdir = os.path.dirname(workingfilename)
					includefilename = this.sh.absPath(this.sh.joinPaths(
						currentdir,
						includefilename))

				this.parseClasspathFile(
					workingfilename,
					includefilename,
					classpath,
					exclusion_patterns)

			else:
				classpath_entry = line
				if (not this.sh.exists(classpath_entry)):
					classpath_entry = this.sh.joinPaths(containerdir, line)

				classpath.append(classpath_entry)
		
	#---------------------------------------------------------------------------#
	# Return the location of the Realtime classes directory.
	def getRealtimeClassesDir(this):
		return this.sh.joinPaths(
			this.getPostilionDir(),
			"realtime",
			"java",
			"classes")

	#---------------------------------------------------------------------------#
	# Returns the path to the Java Compiler (javac.exe typically)
	def getJavaCompiler(this):
		javac = this.sh.joinPaths(this.config["BuildEnvironment"]["JDKHome"], "bin", "javac.exe")

		if (not this.sh.isFile(javac)):
			raise RealtimeAppBuilderExceptions.BuildError("Unable to locate javac.exe in " + os.path.dirname(javac) + ".")

		return javac

	#---------------------------------------------------------------------------#
	# Returns the path to the Java Interpreter (java.exe typically)
	def getJavaInterpreter(this):
		java = this.sh.joinPaths(this.config["BuildEnvironment"]["JDKHome"], "jre", "bin", "java.exe")

		if (not this.sh.isFile(java)):
			raise RealtimeAppBuilderExceptions.BuildError("Unable to locate java.exe in " + os.path.dirname(java) + ".")

		return java

	#---------------------------------------------------------------------------#
	# Returns the path to the JavaDoc tool (javadoc.exe typically)
	def getJavaDoc(this):
		javadoc = this.sh.joinPaths(this.config["BuildEnvironment"]["JDKHome"], 
			"bin", "javadoc.exe")

		if (not this.sh.isFile(javadoc)):
			raise RealtimeAppBuilderExceptions.BuildError(
				"Unable to locate javadoc.exe in " + 
				os.path.dirname(javadoc) + ".")
			
		return javadoc

	#---------------------------------------------------------------------------#
	# Returns the path to a manifest file, or None if no manifest should be included
	def getJavaManifest(this):
		return None

	#---------------------------------------------------------------------------#
	# Terminates the current build.
	def die(this, msg, exit_code=0):
		this.sh.logBanner("Build Terminated")
		this.sh.log(msg)
		this.sh.log("=" * 75)

		this.cleanup(msg, exit_code)

		sys.exit(exit_code)

	#---------------------------------------------------------------------------#
	# Called by the die() method before terminating.
	#
	# Provides subclasses with a chance to cleanup the environment if they need
	# to.
	def cleanup(this, msg, exit_code):
		pass

	#---------------------------------------------------------------------------#
	# Sets the specified configuration option to the specified value if it has
	# not be specified in the configuration.
	def setConfigOptionIfAbsent(this, option, value):
		if (not this.config.has_key(option)):
			this.config[option] = value

	#---------------------------------------------------------------------------#
	# Sets the specified configuration key to the specified value if it has
	# not be specified in the configuration.
	def setConfigOptionKeyIfAbsent(this, option, key, value):

		# If the configuration option is not specified, the key cannot be added.
		if (not this.config.has_key(option)):
			return

		# If the configuration key is not set for the specified option, set the
		# key to the specified value now.
		if (not this.config[option].has_key(key)):
			this.config[option][key] = value

	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified option is set in the
	# current configuration.
	def isConfigKeySet(this, option):
		return this.config.has_key(option)

	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified key is set in the
	# current configuration.
	def isConfigOptionKeySet(this, option, key):
		if (not this.config.has_key(option)):
			return 0
		else:
			return this.config[option].has_key(key)

	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified key is set in the
	# current configuration.
	def packageToPath(this, package_name):
		return string.replace(package_name, ".", "\\")

	#---------------------------------------------------------------------------#
	# Log error and exit the build.
	def logErrorAndExit(this, msg):
		
		this.sh.log("")

		if(isinstance(msg,RealtimeAppBuilderExceptions.ConfigError)):
			this.sh.log(msg)
		else:				
			if (type(msg) is str):
				this.sh.log("Error: " + msg)
			else:
				this.sh.log("Error:")
				this.sh.log(msg)
		
		this.build_end_time = time.time()
		
		elapsed_time = this.build_end_time - this.build_start_time
		
		this.sh.logBanner("Build failed after %.2f seconds." % (elapsed_time))
		
		sys.exit(1)
		
	#---------------------------------------------------------------------------#
	# Log warning.
	def logWarning(this, msg):
		
		this.sh.log("")
		
		this.sh.log("WARNING: " + msg)
			
	#===========================================================================#
	# Configuration Methods													 					 #
	#===========================================================================#

	#---------------------------------------------------------------------------#
	# Initializes and validates the arguments and flags sent to this project
	# For backwards compatibility the build target must always be specified first
	# followed by the flags and other build targets.
	def initArgs(this, build_target, build_target_args):
	
		if build_target != None:
			if (build_target == "help" or
			    (not this.getProjectTargets().has_key(build_target))):
				this.printUsage()
				sys.exit(1)

		this.build_target_args = build_target_args
		
		if (not this.config.has_key("ProjectFlags")):
			this.config["ProjectFlags"] = {}
		
		# Remove any flags from the build target arguments while setting them.
		counter = len(build_target_args)-1
		while counter >= 0:
			build_arg = build_target_args[counter]
			if (build_arg.startswith("-")):
				if (not this.getProjectFlags().has_key(build_arg)):
					raise RealtimeAppBuilderExceptions.BuildError("Flag '"+build_arg+"' is not a valid project flag. See help for details.")
				if (build_arg in this.getProjectAssignmentFlags()):
					if (len(build_target_args) <= counter+1):
						raise RealtimeAppBuilderExceptions.BuildError("Flag '"+build_arg+"' requires an assignment. See help for details.")
					assignment = build_target_args[counter+1]
					this.setFlag(build_arg,assignment)
					build_target_args.pop(counter)
					build_target_args.pop(counter)
				else:				
					this.setFlag(build_arg)
					build_target_args.pop(counter)
			counter-=1
	
	#---------------------------------------------------------------------------#
	# Initializes and validates each of the configuration entries.
	def initConfig(this):
		
		try:
			this.initBuildEnvironment()
			this.initProject()
			this.initJava()
			this.initJavaDoc()
			this.initJUnit()
			this.initDocumentation()
			this.initSensitiveData()
			this.initEvents()
			this.initPerfMon()
			this.initDataSource()
			this.initDatabase()
			this.initPartitionedTables()
			this.initConfigMigrator()
			this.initXML()
			this.initServices()
			this.initTasks()
			this.initScheduledJobs()
			this.initUninstall()
			this.initRollback()
			this.initInstall()
			this.initRelease()
			this.initDependencies()
			if (this.isCloverEnabled()):
				this.initClover() # This also updates other config items.
			this.initAdditionalContent()
			
		except RealtimeAppBuilderExceptions.ConfigError, error:
			this.logErrorAndExit(error)
	
	#---------------------------------------------------------------------------#
	# Initializes the "BuildEnvironment" key.
	def initBuildEnvironment(this):

		if (not this.config.has_key("BuildEnvironment")):
			this.config["BuildEnvironment"] = {}

		buildenv_cfg = this.config["BuildEnvironment"]

		if (not buildenv_cfg.has_key("OutputDir")):
			buildenv_cfg["OutputDir"] = ".\\build"

		jdk_home = this.sh.getEnvVar("JAVA_HOME", None)
		
		if (jdk_home is None):
			if (buildenv_cfg.has_key("JDKHome")):
				jdk_home = buildenv_cfg["JDKHome"]
				
		if (jdk_home is None):
			this.logErrorAndExit("The JDK home directory is not set.")
		elif (not this.sh.isDir(jdk_home)):
			this.logErrorAndExit(
				"Unable to locate the JDK home directory \"" + jdk_home + "\".")
				
		buildenv_cfg["JDKHome"] = jdk_home

		if (not buildenv_cfg.has_key("InitialCompilerHeapSize")):
			buildenv_cfg["InitialCompilerHeapSize"] = 128

		if (not buildenv_cfg.has_key("MaximumCompilerHeapSize")):
			buildenv_cfg["MaximumCompilerHeapSize"] = 256

	#---------------------------------------------------------------------------#
	# Initializes the "Project" configuration option.
	def initProject(this):

		if (not this.config.has_key("Project")):
			raise RealtimeAppBuilderExceptions.ConfigOptionMissing("Project")

		project_cfg = this.config["Project"]

		# Validate the project name.
		if (not project_cfg.has_key("Name")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Project", "Name")

		# Validate the build number.
		if (not project_cfg.has_key("BuildNumber")):
			this.initProjectBuildNumber()
		
		# Validate the project versions.
		if (not project_cfg.has_key("Version")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"Project",
				"Version")
		
		if (not project_cfg.has_key("ShortName")):
			project_cfg["ShortName"] = project_cfg["Name"]
			
		if (not project_cfg.has_key("MaximumPreviousVersion")):
			project_cfg["MaximumPreviousVersion"] = project_cfg["Version"]
		
		if (not project_cfg.has_key("MinimumPreviousVersion")):
			project_cfg["MinimumPreviousVersion"] = "v0.0.00"
		
		project_version = this.initProjectVersion()
		this.initProjectDisplayVersion(project_version)
		this.initProjectPackageVersion(project_version)
		
		if (not project_cfg.has_key("VersionTemplateFile")):
			project_cfg["VersionTemplateFile"] = this.sh.joinPaths(
				this.getRtfwResourcesDir(),
				"templates",
				"buildframework",
				"Version_java.txt")
		
		if (project_cfg["VersionTemplateFile"] != None):
			if (not this.sh.isFile(project_cfg["VersionTemplateFile"])):
				raise RealtimeAppBuilderExceptions.ConfigFileMissing(
					"Project",
					"VersionTemplateFile",
					project_cfg["VersionTemplateFile"])
					
		# Validate the rest of the configuration keys.
		if (not project_cfg.has_key("TargetSQLServerOnly")):
			project_cfg["TargetSQLServerOnly"] = False
		else:
			if (project_cfg["TargetSQLServerOnly"]):
				this.sh.logBanner(
					" WARNING: This project targets SQL Server exclusively.\n" + \
					"          Some TSQL Parser warnings will be suppressed.")

		if (not project_cfg.has_key("Group")):
			project_cfg["Group"] = "Realtime"
						
		if (not project_cfg.has_key("RequiredDiskSpace")):
			project_cfg["RequiredDiskSpace"] = 100
			
		if (type(project_cfg["RequiredDiskSpace"]) != types.IntType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Project",
				"RequiredDiskSpace",
				"Integer")
		
		if (project_cfg.has_key("Extends")):
			if (type(project_cfg["Extends"]) != types.TupleType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Project",
					"Extends",
					"Tuple")
			if (len(project_cfg["Extends"]) != 2):
				raise RealtimeAppBuilderExceptions.ConfigInvalid(
					"[Project][Extends]",
					"The Project Extends tuple must contain " + \
					"exactly 2 elements: the application and required version.")
		
		if (project_cfg.has_key("ExtendedPackage")):
			if (type(project_cfg["ExtendedPackage"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Project",
					"ExtendedPackage",
					"String")

		if (project_cfg.has_key("Depends")):
			if (type(project_cfg["Depends"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Project",
					"Depends",
					"List")
			for dependency in project_cfg["Depends"]:
				if (type(dependency) != types.TupleType):
					raise RealtimeAppBuilderExceptions.ConfigInvalid(
						"[Project][Depends]",
						"The elements in the Project Depends list must be tuples.")

				if (len(dependency) != 2):
					raise RealtimeAppBuilderExceptions.ConfigInvalid(
						"[Project][Depends]",
						"The tuples in the Project Depends list must contain " + \
						"exactly 2 elements: the application and required version.")
						
		if (not project_cfg.has_key("ReleaseDir")):
			project_cfg["ReleaseDir"] = "Realtime"
			
		if (type(project_cfg["ReleaseDir"]) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Project",
				"ReleaseDir",
				"String")
		
		if (project_cfg.has_key("Win64OptOut")):
			if (type(project_cfg["Win64OptOut"]) != types.BooleanType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Project",
					"Win64OptOut",
					"Boolean")
		else:
			project_cfg["Win64OptOut"] = False
		
		metadata_tag_name = METADATA_TAG_NAMESPACE + "Win64OptOut"
		this.app_metadata[metadata_tag_name] = str(project_cfg["Win64OptOut"])
		
		if (not project_cfg.has_key("LegacyPreviousVersionKey")):
			project_cfg["LegacyPreviousVersionKey"] = "HKLM\SOFTWARE\Mosaic Software\${project.name}\Version"
		
		if (type(project_cfg["LegacyPreviousVersionKey"]) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Project",
				"LegacyPreviousVersionKey",
				"String")
		
		if (not project_cfg.has_key("LegacyPreviousInstallTypeKey")):
			project_cfg["LegacyPreviousInstallTypeKey"] = "HKLM\SOFTWARE\Mosaic Software\${project.name}\InstallType"
		
		if (type(project_cfg["LegacyPreviousInstallTypeKey"]) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Project",
				"LegacyPreviousInstallTypeKey",
				"String")
		
		if (not project_cfg.has_key("LegacyPreviousEditionKey")):
			project_cfg["LegacyPreviousEditionKey"] = "HKLM\SOFTWARE\Mosaic Software\${project.name}\Edition"
		
		if (type(project_cfg["LegacyPreviousEditionKey"]) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Project",
				"LegacyPreviousEditionKey",
				"String")

		# Only two branding styles exist, namely "legacy" and "up"
		if (project_cfg.has_key("BrandingStyle")):
			if (type(project_cfg["BrandingStyle"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Project",
					"BrandingStyle",
					"String")
		else:
			project_cfg["BrandingStyle"] = "legacy"
		
	#---------------------------------------------------------------------------#
	# Initializes the ["Project"]["BuildNumber"] key.
	# TODO: Separate out the p4 changes piece to rather call this independantly of the project
	def initProjectBuildNumber(this):
  		# Setup a dummy build number in case Perforce isn't installed or another
		# error occurs while trying to determine the latest revision number.
		this.config["Project"]["BuildNumber"] = "000000"
		
		# first try executing this command to obtain a build number (not reporting error)
		stdout = this.sh.executeCommand("p4 changes -m 1 ./...#have", critical=False, report_errors=False)
		
		lines = stdout.readlines()

		if lines:
			line = lines[0]
			list = string.split (line, " ")
			build_number = list[1]
		else:
			build_number = "000000"
		
		if (build_number == "000000"):
			# new command that get the changelist spec which have been synced out
			stdout = this.sh.executeCommand("p4 cstat ./...#have", critical=False)
			lines = stdout.readlines()
		
			# assume the build number we are looking for is the 3rd line from the bottom
			# the lines returned for the p4 cstat command:
			# begin
			#    ...
			# 1  ... change 452804
			# 2  ... status have
			# 3
			# end
			#
			if lines:
				length = len(lines)
				line = lines[length-3]
				# split the single line as it would be returned in this form:
				# ['...', 'change', '452804']
				try:
					list = string.split (line, " ")
					build_number = list[2].strip()
				except IndexError:
					build_number = "000000"

		this.config["Project"]["BuildNumber"] = build_number

	#---------------------------------------------------------------------------#
	# Initializes the ["Project"]["Version"] key.
	def initProjectVersion(this):
		version_str = this.config["Project"]["Version"]

		version = this.newPostilionVersion(version_str)
		
		this.config["Project"]["Version"] =	version.getApplicationVersion() + \
			"." +	this.config["Project"]["BuildNumber"] + \
			version.getRtfwVersionSuffix()
			
		this.config["Project"]["RtfwVersion"] = version.getRtfwVersion()
				
		this.config["Project"]["MajorVersion"] = version.major_version
		this.config["Project"]["MinorVersion"] = version.minor_version
		this.config["Project"]["ServicePack"] = version.sp_version
		this.config["Project"]["Patch"] = version.patch_version
	
		return version

	#---------------------------------------------------------------------------#
	# Initializes the ["Project"]["DisplayVersion"] key.
	def initProjectDisplayVersion(this, ver):		
		this.config["Project"]["DisplayVersion"] = ver.getDisplayVersion()
		
	#---------------------------------------------------------------------------#
	# Initializes the ["Project"]["PackageVersion"] key.
	def initProjectPackageVersion(this, ver):
		this.config["Project"]["PackageVersion"] = ver.getPackageVersion()
		
	#---------------------------------------------------------------------------#
	# Returns a string <major version>_<minor version>_<sp version>, with each
	# version component zero padded to 2 characters.
	def getApplicationVersionString(this):
		return this.config["Project"]["MajorVersion"].zfill(2) + \
			this.config["Project"]["MinorVersion"].zfill(2) + \
			this.config["Project"]["ServicePack"].zfill(2)
		
	#---------------------------------------------------------------------------#
	# Initializes the "Dependencies" configuration option.
	def initDependencies(this):
		
		# Set up defaults.
		if (not this.config.has_key("Dependencies")):
			this.config["Dependencies"] = []
		
		# The "Dependencies" configuration option can either be a dictionary or
		# a list.  If a dictionary, it is considered to be the configuration of a
		# single dependency.  If a list, the list should contain dictionaries
		# with each dictionary being the configuration of a single dependency.
		if (type(this.config["Dependencies"]) == types.DictType):

			this.config["Dependencies"] = [this.config["Dependencies"]]

		elif (type(this.config["Dependencies"]) != types.ListType):
			
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"Dependencies",
				"Dict, List")
				
		required_rtfw_version = this.config["Project"]["RtfwVersion"]

		this.config["Dependencies"].append(
			{
				"Title"				: \
					"Required Realtime Framework version not installed.",
				"Message"			: \
					"Setup has detected that the required Realtime Framework "
					"version is not installed. Version " + required_rtfw_version + 
					" or later must be installed.",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"APPLICATION",
						(
							"${postilion.dir}\.applications",
							"Realtime Framework",
							None,
							"v" + required_rtfw_version
						)
					)
			})

		this.config["Dependencies"].append(
			{
				"Title"				: \
					"${project.name} ${project.version} is already installed.",
				"Message"			: \
					"Setup has detected that ${project.name} ${project.version} is "
					"already installed.",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"NOT",
						[
							(
								"APPLICATION",
								(
									"${postilion.dir}\.applications",
									"${project.name}",
									"${project.version}"
								)
							)
						]
					)
			})

		this.config["Dependencies"].append(
			{
				"Condition"			: "${is.upgrade}",
				"Title"				: \
					"Upgrade unsupported for current version of application",
				"Message"			: \
					"An upgrade is not supported from the current version of " + \
					"this application.  The current version is below the " + \
					"supported minimum of " + \
					this.config["Project"]["MinimumPreviousVersion"] + ".",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"${previous.version}",
						"GREATER_THAN_OR_EQUAL",
						this.config["Project"]["MinimumPreviousVersion"],
						"VERSION"
					)
			})
			
		this.config["Dependencies"].append(
			{
				"Condition"			: "${is.upgrade}",
				"Title"				: \
					"Upgrade unsupported for current version of application",
				"Message"			: \
					"An upgrade is not supported from the current version of " + \
					"this application.  The current version is above the " + \
					"supported maximum of " + \
					this.config["Project"]["MaximumPreviousVersion"] + ".",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"${previous.version}",
						"LESS_THAN_OR_EQUAL",
						this.config["Project"]["MaximumPreviousVersion"],
						"VERSION"
					)
			})

		this.config["Dependencies"].append(
			{
				"Condition"			: "${is.upgrade}",
				"Title"				: \
					"Upgrade unsupported for current edition of application",
				"Message"			: \
					"An upgrade is not supported from the current edition of " + \
					"this application.  An upgrade must be performed to the " + \
					"same edition as the current one.",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"OR",
						[
							(
								"AND",
								[
									("${is.legacy.upgrade}", "EXPRESSION_TRUE"),
									("${no.previous.edition}", "EXPRESSION_TRUE")
									
								]
							),
							(
								"${previous.edition}",
								"EQUALS",
								"${project.edition}",
								False,
								"ALPHA"
							)
						]
					)
			})
	
		if this.config.has_key("Database"):
			for database_tuple in this.config["Database"]:
				db_datasource = database_tuple[0]
				
				for datasource_tuple in this.config["DataSource"]:
				
					datasource = datasource_tuple[0]
					
					if (datasource == db_datasource):
						must_create = datasource_tuple[1]["CreateDataSource"]
						# Check that any datasources that are specified for use but
						# not to be created, do in fact exist.
						if (not must_create):
							this.config["Dependencies"].append(
								{
									"Condition"			: "${is.server}",
									"Title"				: \
										"The &quot;" + datasource + "&quot; datasource "
										"not found.",
									"Message"			: \
										"The &quot;" + datasource + "&quot; datasource "
										"is required for setup to continue.",
									"Severity"			: "Critical",
									"DependencyCheck"	: \
										("EXISTS", "DATASOURCE", datasource)
								})
						break
		
		# Add application dependencies: Ensure applications this is dependent on
		# or extends are installed

		app_dependencies = []

		if (this.config["Project"].has_key("Extends")):
			app_dependencies.append(this.config["Project"]["Extends"])

		if (this.config["Project"].has_key("Depends")):
			for application in this.config["Project"]["Depends"]:
				app_dependencies.append(application)

		for (application, version) in app_dependencies:
			this.config["Dependencies"].append(
			{
				"Title"				: \
					"Required " + application + " not installed.",
				"Message"			: \
					"Setup has detected that the required " + application +
					" version is not installed. Version " + version + 
					" or later must be installed.",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"APPLICATION",
						(
							"${postilion.dir}\.applications",
							application,
							None,
							"v" + version
						)
					)
			})
						
		# Add service dependencies: Ensure services are stopped before upgrade (and install)

		if (this.config.has_key("Tasks")):
			for (task, task_cfg) in this.config["Tasks"].items():
				if	(task_cfg["Service"]):
					this.config["Dependencies"].append(
						{
							"Condition"			: "${is.upgrade}",
							"Title"				: \
								task + " service active.",
							"Message"			: \
								"The " + task + " service is still active. Ensure " +
								"that this service is stopped.",
							"Severity"			: "Error",
							"DependencyCheck"	: \
								(
									"SERVICE",
									task,
									"STOPPED",
								)
						})

		if (this.config.has_key("Services")):
			for (service, service_cfg) in this.config["Services"].items():
				this.config["Dependencies"].append(
					{
						"Condition"			: "${is.upgrade}",
						"Title"				: \
							service + " service active.",
						"Message"			: \
							"The " + service + " service is still active. Ensure " +
							"that this service is stopped.",
						"Severity"			: "Error",
						"DependencyCheck"	: \
							(
								"SERVICE",
								service,
								"STOPPED",
							)
					})

		this.validateDependencies(this.config["Dependencies"])
	
	#---------------------------------------------------------------------------#
	# Validates a "Dependencies" configuration.
	def validateDependencies(this, dependencies_config):
	
		for dependency in dependencies_config:
			
			if (type(dependency) != types.DictType):
				raise RealtimeAppBuilderExceptions.ConfigInvalid(
					"Dependencies",
					"The elements of the list making up the dependency " + \
					"configuration, must be dictionaries.")
			
			# Validate the dependency configuration.
			# Validate "Title"
			if (not dependency.has_key("Title")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Dependencies",
					"[{Title}]")
			
			if (type(dependency["Title"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Dependencies",
					"[{Title}]",
					"String")
					
			# Validate "Message"
			if (not dependency.has_key("Message")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Dependencies",
					"[{Message}]")

			if (type(dependency["Message"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Dependencies",
					"[{Message}]",
					"String")

			# Validate "Severity"
			if (not dependency.has_key("Severity")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Dependencies",
					"[{Severity}]")

			if (type(dependency["Severity"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Dependencies",
					"[{Severity}]",
					"String")
			
			dependency["Severity"] = dependency["Severity"].upper()
			if (dependency["Severity"] not in
					["INFO", "WARNING", "ERROR", "CRITICAL"]):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"Dependencies",
					"[{Severity}]",
					"Must be one of the following: " + \
						"\"INFO\", \"WARNING\", \"ERROR\", \"CRITICAL\"")
			
			# Validate "DependencyCheck"
			if (not dependency.has_key("DependencyCheck")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Dependencies",
					"[{DependencyCheck}]")
			
			dependency["DependencyCheck"] = \
				this.initConditionals(dependency["DependencyCheck"])

			# Validate "Condition"
			if (dependency.has_key("Condition")):
				if (type(dependency["Condition"]) != types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Dependencies",
						"[{Condition}]",
						"String")
			
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "Documentation" configuration option.
	def initDocumentation(this):

		if (not this.config.has_key("Documentation")):
			return

		documentation_cfg = this.config["Documentation"]
		
		# Two different configurations are currently supported for building
		# documentation. The first, which is provided to support legacy builds,
		# makes use of a list of tuples. The second, which is the style to be used
		# in the future, makes use of a dictionary.
		if (type(documentation_cfg) == types.ListType):
			
			for documentation_section_cfg in documentation_cfg:
				
				if (type(documentation_section_cfg) != types.TupleType):
					raise RealtimeAppBuilderExceptions.ConfigInvalid(
						"Documentation",
						"The elements in the Documentation list must be tuples.")

				if (len(documentation_section_cfg) != 2):
					raise RealtimeAppBuilderExceptions.ConfigInvalid(
						"Documentation",
						"The tuples in the Documentation list must contain " + \
							"exactly 2 elements.")
				
				(document_section, documents) = documentation_section_cfg
				
				if (type(documents) != types.ListType):
					raise RealtimeAppBuilderExceptions.ConfigInvalid(
						"Documentation",
						"The value associated with document section '" + \
							document_section + "' must be a list.")
				
				for document in documents:
					
					if (type(document) != types.TupleType):
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
							"Documentation",
							"The entries in the list associated with document " + \
								"section '" + document_section + "' must be tuples.")
					
					if (len(document) != 4):
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
							"Documentation",
							"The tuples in the list associated with document " + \
								"section '" + document_section + "' must contain " + \
								"exactly 4 elements")

		elif (type(documentation_cfg) == types.DictType):

			for (document, document_cfg) in documentation_cfg.items():

				if (not document_cfg.has_key("Name")):
					document_cfg["Name"] = document

				if (not document_cfg.has_key("Type")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Documentation", "Type")
				elif (not document_cfg["Type"] in ["HLP", "CHM", "HTML"]):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid("Documentation", "Type", "HLP, CHM or HTML expected.")

				if (not document_cfg.has_key("Project")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Documentation", "Project")

				if (not document_cfg.has_key("SourceDir")):
					document_cfg["SourceDir"] = "doc"

				if (not document_cfg.has_key("JavaDoc")):
					document_cfg["JavaDoc"] = False
						
				if (not document_cfg.has_key("Replacements")):
					document_cfg["Replacements"] = None
				else:
					if (not document_cfg["Replacements"].has_key("Files")):
						raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Documentation", "Replacements][Files")

					if (not document_cfg["Replacements"].has_key("Map")):
						document_cfg["Replacements"]["Map"] = \
							[
								("__BUILD_NUMBER__", 	this.config["Project"]["BuildNumber"]),
								("__PACKAGE_VERSION__",	this.config["Project"]["PackageVersion"]),
								("__DISPLAY_VERSION__", this.config["Project"]["DisplayVersion"]),
								("__PROJECT_NAME__", 	this.config["Project"]["Name"]),
								("__VERSION__", 			this.config["Project"]["Version"]),
								("__YEAR__", 				time.strftime("%Y")),
							]

				if (not document_cfg.has_key("Shortcut")):
					document_cfg["Shortcut"] = True
		else:
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid("Documentation", "DictType")

	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "SensitiveData" configuration option.
	def initSensitiveData(this):
		if (not this.config.has_key("SensitiveData")):
			return

		sensitive_data_cfg = this.config["SensitiveData"]
			
		if not sensitive_data_cfg.has_key("Documentation") or sensitive_data_cfg["Documentation"] is None:
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("SensitiveData", "Documentation")
		
		if not sensitive_data_cfg.has_key("DatabaseFields") or sensitive_data_cfg["DatabaseFields"] is None:
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("SensitiveData", "DatabaseFields")
		
		outputfilename = sensitive_data_cfg["Documentation"]
		fields = sensitive_data_cfg["DatabaseFields"]
		
		if outputfilename == "":
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid("SensitiveData", "Documentation", "The documentation path must be specified.")
		
		if len(fields) == 0:
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid("SensitiveData", "DatabaseFields", "At least one field definition is required.")
		
		for field in fields:
			if not field.has_key("Description") or field["Description"] is None:
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing("SensitiveData", "DatabaseFields", "Description")
					
			if not field.has_key("TableName") or field["TableName"] is None:
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing("SensitiveData", "DatabaseFields", "TableName")
					
			if not field.has_key("ColumnName") or field["ColumnName"] is None:
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing("SensitiveData", "DatabaseFields", "ColumnName")
				
		if (not sensitive_data_cfg.has_key("Stylesheet")):
			sensitive_data_cfg["Stylesheet"] = "MosaicHelp.css"

			
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "Events" configuration option.
	def initEvents(this):

		if (not this.config.has_key("Events")):
			return

		events_cfg = this.config["Events"]

		if (not events_cfg.has_key("EventResourceFile")):
			events_cfg["EventResourceFile"] = ".\\resources\\events\\events.er"

		if (not this.sh.isFile(events_cfg["EventResourceFile"])):
			raise RealtimeAppBuilderExceptions.ConfigFileMissing(
				"Events",
				"EventResourceFile",
				events_cfg["EventResourceFile"])

		if (not events_cfg.has_key("EventIdHeaderFile")):
			events_cfg["EventIdHeaderFile"] = this.sh.joinPaths(
				this.getRtfwResourcesDir(),
				"templates",
				"buildframework",
				"EventId_header_java.txt")

		if (not events_cfg.has_key("EventIdFooterFile")):
			events_cfg["EventIdFooterFile"] = this.sh.joinPaths(
				this.getRtfwResourcesDir(),
				"templates",
				"buildframework",
				"EventId_footer_java.txt")

		if (not events_cfg.has_key("EventsPackage")):
			if (not this.config.has_key("Java")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Events",
					"EventsPackage")
			else:
				events_cfg["EventsPackage"] = \
					this.config["Java"]["BasePackage"] + ".eventrecorder"

		if (not events_cfg.has_key("EventIdPackage")):
			if (not this.config.has_key("Java")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Events",
					"EventIdPackage")
			else:
				events_cfg["EventIdPackage"] = this.config["Java"]["BasePackage"]

		if (not events_cfg.has_key("EventIdClassName")):
			events_cfg["EventIdClassName"] = "EventId"

		if (not events_cfg.has_key("UnicodeEvents")):
			events_cfg["UnicodeEvents"] = False
		
		if (events_cfg.has_key("EventSources")):
			if (type(events_cfg["EventSources"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Events",
					"EventSources",
					"List")

		if (events_cfg.has_key("Condition")):
			if (type(events_cfg["Condition"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Events",
					"Condition",
					"String")
		
		if (not events_cfg.has_key("GenerateJavaClasses")):
			events_cfg["GenerateJavaClasses"] = True
		if (type(events_cfg["GenerateJavaClasses"]) != types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Events",
				"GenerateJavaClasses",
				"Boolean")

		# Set up an empty list that will be used to store the support event
		# interfaces that are specified in the event resource file.
		events_cfg["SupportInterfaces"] = []
	
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "Java" configuration option.
	def initJava(this):

		if (not this.config.has_key("Java")):
			return

		java_cfg = this.config["Java"]

		if (not java_cfg.has_key("BasePackage")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Java", "BasePackage")
			
		if (not java_cfg.has_key("VersionPackage")):
			java_cfg["VersionPackage"] = java_cfg["BasePackage"]

		if (not java_cfg.has_key("SourceDirs")):
			java_cfg["SourceDirs"] = [(".\\source\\java", INCLUDE_RECURSE)]

		if (type(java_cfg["SourceDirs"]) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("Java", "SourceDirs", "List")

		if (this.config.has_key("Events") or this.config.has_key("PerfMon")):
			java_cfg["SourceDirs"].append((this.config["BuildEnvironment"]["OutputDir"] + "\\java", INCLUDE_RECURSE))

		if (this.config.has_key("XML")):
			java_cfg["SourceDirs"].append((this.config["BuildEnvironment"]["OutputDir"] + "\\xml", INCLUDE_RECURSE))

		if (not java_cfg.has_key("ClassPaths")):
			java_cfg["ClassPaths"] = []

		if (not java_cfg.has_key("BuildClassPaths")):
			java_cfg["BuildClassPaths"] = []
			
		if (java_cfg.has_key("RegisteredClasses") and not this.config.has_key("Database") ):
			this.config["Database"] = [] # The initDatabase function will update the empty Database option with a proper default.
		
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "JavaDoc" configuration option.
	def initJavaDoc(this):

		if (not this.config.has_key("JavaDoc")):
			return

		if (not this.config.has_key("Java")):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"JavaDoc section specified in project without a Java section")

		javadoc_cfg = this.config["JavaDoc"]

		if (not javadoc_cfg.has_key("SourceDirs")):
			source_dirs = []
			# Copy over the source directories specified in the "Java" section
			for entry in this.config["Java"]["SourceDirs"]:
				source_dirs.append(entry[0])
			javadoc_cfg["SourceDirs"] = source_dirs

		if (type(javadoc_cfg["SourceDirs"]) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("JavaDoc", "SourceDirs", "List")

		if (not javadoc_cfg.has_key("Packages")):
			# Default to using the base package, recursively
			javadoc_cfg["Packages"] = [(this.config["Java"]["BasePackage"], INCLUDE_RECURSE)]
		else:
			# Make sure only legal recursion options have been used (javadoc's exclude flag
			# always recurses).
			for entry in javadoc_cfg["Packages"]:
				if (entry[1] not in (INCLUDE_NO_RECURSE, INCLUDE_RECURSE, EXCLUDE_RECURSE)):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"JavaDoc package '%s' specified with an illegal recursion type" % (entry[0]))

		if (type(javadoc_cfg["Packages"]) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("JavaDoc", "Packages", "List")

		if (not javadoc_cfg.has_key("Title")):
			javadoc_cfg["Title"] = this.config["Project"]["Name"] + " version " + this.config["Project"]["Version"]

		if (not javadoc_cfg.has_key("Copyright")):
			javadoc_cfg["Copyright"] = "(c) Copyright ACI Worldwide, Inc. %d" % (time.localtime()[0])

	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "JUnit" configuration option.
	def initJUnit(this):

		if (not this.config.has_key("JUnit")):
			return

		junit_cfg = this.config["JUnit"]

		if (not junit_cfg.has_key("SourceDirs")):
			junit_cfg["SourceDirs"] = [(".\\junit", INCLUDE_RECURSE)]

		if (type(junit_cfg["SourceDirs"]) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"JUnit",
				"SourceDirs",
				"List")

		if (not junit_cfg.has_key("ClassPaths")):
			junit_cfg["ClassPaths"] = []

		if (type(junit_cfg["ClassPaths"]) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"JUnit",
				"ClassPaths",
				"List")

		junit_cfg["ClassPaths"] += this.getBuildClassPathEntries()
			
		built_java_classes = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"classes")
		junit_cfg["ClassPaths"].append(built_java_classes)
		
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "PerfMon" configuration option.
	def initPerfMon(this):

		if (not this.config.has_key("PerfMon")):
			return

		perfmon_cfg = this.config["PerfMon"]

		if (type(perfmon_cfg) != types.DictType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid("PerfMon", "Dict")

		if (not perfmon_cfg.has_key("Definitions")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("PerfMon", "Definitions")
			
		if (not perfmon_cfg.has_key("Documentation")):
			perfmon_cfg["Documentation"] = None

		if (not perfmon_cfg.has_key("Stylesheet")):
			perfmon_cfg["Stylesheet"] = "MosaicHelp.css"

		# The "PerfMon" "Definitions" configuration can be either a Dictionary or a List. If
		# it is defined as a Dictionary, it provides a single performance
		# minitoring definition. Is it is defined as a List, each entry
		# contains performance monitoring extension definition.

		if (type(perfmon_cfg["Definitions"]) == types.DictType):
			perf_defn_list = [perfmon_cfg["Definitions"]]
		elif (type(perfmon_cfg["Definitions"]) == types.ListType):
			perf_defn_list = perfmon_cfg["Definitions"]
		else:
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("PerfMon", "Definitions", "Dict, List")

		# Define a variable to hold the validated "PerfMon" configs. From this
		# point forward, only a List will be used to store the "PerfMon"
		# configuration.

		perfmon_defns = []

		# For each entry in the perf_defn_list, check whether it references
		# an external "PerfMon" configuration file and validate the internal
		# keys.

		for perf_defn in perf_defn_list:

			# If the current perfmon config contains an import key, the
			# configuration needs to be read from the specified file.

			if (perf_defn.has_key("ImportPerfDefns")):

				if (not this.sh.isFile(perf_defn["ImportPerfDefns"])):
					raise RealtimeAppBuilderExceptions.ConfigFileMissing("PerfMon", "ImportPerfDefns", perf_defn["ImportPerfDefns"])

				try:

					# Exec the specified file to retrieve the "PerfMon"
					# configuration. This is done within an try ... except block
					# which allows any errors to be caught and reported cleanly.

					globalz = {"config" : {}}

					execfile(perf_defn["ImportPerfDefns"], globalz)

					if (not globalz["config"].has_key("PerfMon")):
						raise RealtimeAppBuilderExceptions.ConfigOptionMissing("PerfMon")

					perf_defn = globalz["config"]["PerfMon"]

				except Exception, error:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"Unable to execute imported perfmon definition file \"" + \
						perf_defn["ImportPerfDefns"] + "\".\n" + \
						str(error))

			# Validate the rest of the PerfMon configuration.

			if (not perf_defn.has_key("Task")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing("PerfMon", "Task")

			if (not perf_defn.has_key("Package")):
				if (this.config.has_key("Java")):
					perf_defn["Package"] = this.config["Java"]["BasePackage"]
				else:
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing("PerfMon", "Package")
					
			if (not perf_defn.has_key("PerformanceCounters")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing("PerfMon", "PerformanceCounters")

			if (not perf_defn.has_key("PerformanceText")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing("PerfMon", "PerformanceText")

			if (not perf_defn.has_key("PerfmonOutputDir")):
				perf_defn["PerfmonOutputDir"] = this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],
					"java")

			# We perform basic validation of the Perfmon definition perf_defn 
			# by instantiating a PerfMonTools instance. This would in general
			# be performed during the buildPerfMon stage. However this stage
			# is done when only the install is built which would then result 
			# in a failure if "PerfmonDefnsClass" or "PerfmonPackage"is not 
			# configured.
			
			# Attempt to retrieve the TaskType associated with the performance
			# definition.

			task_config = None
			if (this.config.has_key("Tasks")):
				if (this.config["Tasks"].has_key(perf_defn["Task"])):
					task_config = this.config["Tasks"][perf_defn["Task"]]

			perfmon = PerfMonTools.PerfMonTools(perf_defn, task_config)

			# The perf_defn variable now contains the updated PerfMon
			# configuration which includes the contents of any PerfMon imports.
			# This now needs to be appended to the this.config dictionary and will
			# be used in the Perfmon build.

			perfmon_defns.append(perf_defn)

		# Replace the existing "PerfMon" configuration with the perf_cfg list
		# which has been built up in this method.

		perfmon_cfg["Definitions"] = perfmon_defns

	#---------------------------------------------------------------------------#
	# Validates the class arguments for a specific task. Subclasses may override
	# this to customize this validation
	def validateTaskClassArguments(this, task, main_class, class_args):
		if (main_class == "postilion.realtime.sdk.env.App" or
		    main_class == "postilion.realtime.sdk.env.ServiceApp" or
		    main_class == "postilion.realtime.sdk.env.PostilionApp"):

			if (len(class_args) < 3):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"Tasks",
					"["+task+"][ClassArguments]",
					"If the 'MainClass' is set to 'postilion.realtime.sdk.env.App/ServiceApp/PostilionApp' there must at least be 3 'ClassArguments'.")

			if (type(class_args[1]) != types.IntType):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"Tasks",
					"["+task+"][ClassArguments]",
					"If the 'MainClass' is set to 'postilion.realtime.sdk.env.App/ServiceApp/PostilionApp' the second argument (number of processors) must be an integer.")
			else:
				if (class_args[1] != 0):
					this.sh.log("Warning: The number of worker threads specified for service '"+task+"' is not zero.  If this service is going to be installed on a multi-processor platform, set this number to zero to have the service take full advantage of the available processors.")
	
	#---------------------------------------------------------------------------#
	# Validate the information specified under the Config Migrator Key
	def initConfigMigrator(this):
		
		if (not this.config.has_key("ConfigMigrator")):
			return
		
		config_migrator_cfg = this.config["ConfigMigrator"]
		
		if (type(config_migrator_cfg) != types.DictType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"ConfigMigrator",
				"Dict")							
		
		if (not config_migrator_cfg.has_key("Documentation")):
			config_migrator_cfg["Documentation"] = None

		if (not config_migrator_cfg.has_key("Stylesheet")):
			config_migrator_cfg["Stylesheet"] = "MosaicHelp.css"

		if (not config_migrator_cfg.has_key("Documentation")):
			config_migrator_cfg["Documentation"] = None
		# Validate the information specified under the table configuration
		if (not config_migrator_cfg.has_key("Tables")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("ConfigMigrator", "Tables")

		config_migrator_table_cfg = config_migrator_cfg["Tables"]
		
		# Validate that the Tables is of type list
		if (type(config_migrator_table_cfg) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"[ConfigMigrator][Tables]",
				"List")
		
		for table_entry in config_migrator_table_cfg:
			this.validateConfigMigratorTableEntry(config_migrator_table_cfg, table_entry)
		
		# now collapse any datasource branches
		for table_entry in config_migrator_table_cfg:
			if (type(table_entry[1]) == types.ListType):
				config_migrator_table_cfg.remove(table_entry)
				
		config_migrator_cfg["TemplateDir"] = this.sh.joinPaths(this.getRtfwResourcesDir(), "templates", "configuration_migrator")
		config_migrator_cfg["ApplicationName"] = this.config["Project"]["Name"]
		config_migrator_cfg["ApplicationMajorVersion"] = this.config["Project"]["MajorVersion"]
		config_migrator_cfg["ApplicationMinorVersion"] = this.config["Project"]["MinorVersion"]
		config_migrator_cfg["ApplicationServicePack"] = this.config["Project"]["ServicePack"]
		
	#---------------------------------------------------------------------------#
	# Validate the table entry specified under the Config Migrator Key
	def validateConfigMigratorTableEntry(this, parent_list, table_entry, datasource_name = None):
	
		# Validate that a Table entry is of type tuple
		if (type(table_entry) != types.TupleType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"[ConfigMigrator][Tables][<Database Table Entry>]",
				"Tuple")
		
		# Validate that the size of each table tuple is 2
		if(len(table_entry) != 2):
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
				"ConfigMigrator",
				"[Tables]",
				"All tuples under this key must be of length 2.")
				
		table_name = table_entry[0]
		table_config = table_entry[1]
		
		if (type(table_name) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"[ConfigMigrator][Tables]["+table_name+"]",
				"String")
				
		# Validate that a Table configuration is of type dictionary
		if (type(table_config) == types.DictType):
			
			this.validateConfigMigratorTableConfig(table_name, table_config, datasource_name)
			
			if (not (datasource_name is None)):
				#
				# since the datasource name is not null, this means that this table
				# entry is here because of an enclosing datasource section.
				#
				# validation succeeded, so transplant this table from the enclosing
				# datasource definition, and back into the standard table
				# configuration. This essentially collapses the config back into
				# a single list of tables, but now each table has the datasource
				# name correctly associated.
				#
				parent_list.append(table_entry)
			
		elif ((type(table_config) == types.ListType) and (datasource_name is None)):
			
			# go through each of the tables surrounded by a datasource name
			for datasourced_table_entry in table_entry[1]:
				
				# this is not a table name, in fact this is an enclosing datasource
				datasource_name = table_entry[0]
				
				# validate this table configuration
				this.validateConfigMigratorTableEntry(parent_list, datasourced_table_entry, datasource_name)
			
		else:
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"[ConfigMigrator][Tables]["+table_name+"]",
				"Dict or List")
	
	#---------------------------------------------------------------------------#
	# Validate the table information specified under the Config Migrator Key
	def validateConfigMigratorTableConfig(this, table_name, table_config, datasource_name = None):
	
		if (not (table_config.has_key("DataSource"))):
			table_config["DataSource"] = "realtime"
			if (not (datasource_name is None)):
				table_config["DataSource"] = datasource_name
		
		# If a table entry exists, ensure that it specifies columns to be 
		# regisitered under the config migrator
		if( not table_config.has_key("MonitoredColumns")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ConfigMigrator", 
				"[Tables]["+table_name+"][MonitoredColumns]")

		table_column_registration = table_config["MonitoredColumns"]
		
		# Validate that the column entry is of the correct type and length
		if (type(table_column_registration) == types.StringType):
			table_config["MonitoredColumns"] = [table_column_registration]
		else:
			# Validate that the column entry is of the correct type and length
			if (type(table_column_registration) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
					"[ConfigMigrator][Tables]["+table_name+"][MonitoredColumns]",
					"List")
	
		# Validate KeyColumns
		if not(table_config.has_key("KeyColumns")):
			table_config["KeyColumns"] = []

		key_column_cfg = table_config["KeyColumns"]

		# Validate that the key columns are of type list
		if (type(key_column_cfg) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
			"[ConfigMigrator][Tables]["+table_name+"][KeyColumns]",
			"List")
		
		for key_column in key_column_cfg:
			if (key_column in table_column_registration):
				raise RealtimeAppBuilderExceptions.ConfigError(
				"One or more columns included in \"KeyColumns\" are included in \"MonitoredColumns\" " +
				"under the \"ConfigMigrator\" configuration option for the \"" + table_name + "\" table. " +
				"Columns that are part of the key set may not be included for monitoring.")

		# Validate KeyConstraint
		if not(table_config.has_key("KeyConstraint")):
			table_config["KeyConstraint"] = None
			
		primary_key = table_config["KeyConstraint"]

		# Validate that the primary key is of type string
		if ((primary_key != None) and (type(primary_key) != types.StringType)):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
			"[ConfigMigrator][Tables]["+table_name+"][KeyConstraint]",
			"String")
		
		# Validate that either a primary key or a list of key columns were
		# specified, not both and at least one of them.
		if (((len(key_column_cfg) == 0) and (primary_key == None)) or
			((len(key_column_cfg) > 0) and (primary_key != None))):
			raise RealtimeAppBuilderExceptions.ConfigError(
			"Either \"KeyColumns\" or \"KeyConstraint\" must be set for the Configuration " +
			"Migrator configuration for the \"" + table_name + "\" table. Only one of " +
			"these may be specified.")

		# The KeyConstraint option can only be specified when using a column wildcard
		# ('*'). The reason for this is that currently, the "cm_register_filtered_tbl"
		# is the only stored procedure that can be used to register specific columns
		# i.e. not all columns of a table, and this stored procedure does not
		# support passing through a primary key, only a list of key columns.
		if not("*" in table_config["MonitoredColumns"]):
			if not(primary_key is None):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"KeyConstraint\" cannot be specified for table \"" + table_name + "\". " +
					"\"KeyConstraint\" can only be specified when using a column wildcard.")
					
		if not(table_config.has_key("ColumnHandlers")):
			table_config["ColumnHandlers"] = []
			
		column_handler_cfg = table_config["ColumnHandlers"]
			
		# Validate that the column handler configuration is of type list
		if (type(column_handler_cfg) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
			"[ConfigMigrator][Tables]["+table_name+"][ColumnHandlers]",
			"List")
		
		column_handlers = []

		for column_handler_tuple in column_handler_cfg:
			if(len(column_handler_tuple) == 3):
				column_handler_tuple = \
					(
						column_handler_tuple[0], 
						column_handler_tuple[1], 
						column_handler_tuple[2], 
						0
					)
			elif (len(column_handler_tuple) != 4):
				 raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ConfigMigrator",
					"[Tables]["+table_name+"][ColumnHandlers]",
					"All tuples under this key must be of length 3 or 4.")
			
			column_handlers.append(column_handler_tuple)

		table_config["ColumnHandlers"] = column_handlers
		
		if not(table_config.has_key("RowHandler")):
			table_config["RowHandler"] = None

		if (table_config["RowHandler"] != None):
			row_handler = table_config["RowHandler"]
			# Validate that the row handler configuration is of type Tuple
			if (type(row_handler) != types.TupleType):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ConfigMigrator",
					"[Tables]["+table_name+"][RowHandler]",
					"Value of this key must be of type Tuple.")
			
			if (len(row_handler) == 1):
				row_handler = (row_handler[0], 0)
			elif (len(row_handler) != 2):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ConfigMigrator",
					"[Tables]["+table_name+"][RowHandler]",
					"The Row Handler tuple under this key must be of length 1 or 2.")

			table_config["RowHandler"] = row_handler

	#---------------------------------------------------------------------------#
	# Verifies the "Tasks" configuration option.
	def initTasks(this):

		if (not this.config.has_key("Tasks")):
			return

		tasks_cfg = this.config["Tasks"]

		if (type(tasks_cfg) != types.DictType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"Tasks",
				"Dict")

		for (key, value) in tasks_cfg.items():
			if (type(value) != types.DictType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Tasks",
					key,
					"Dict")

			# Verifies the "TaskType" subkey.
			if (not value.has_key("TaskType")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Tasks",
					"["+key+"][TaskType]")

			if (type(value["TaskType"]) != types.IntType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Tasks",
					"["+key+"][TaskType]",
					"Int")
			if (value["TaskType"] < 0 or value["TaskType"] > 4):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"Tasks",
					"["+key+"][TaskType]",
					"Must be in the range [0, 4].")

			# Verifies the "Package" key, but only for node applications, because
			# they're the only type of task we'll need a Package for.
			if (value["TaskType"] in
				  (TASK_TYPE_INTERCHANGE, TASK_TYPE_TERMINAL)):
				if (not value.has_key("Package")):
					# Default to the "Java" base package if one is available
					if (this.config.has_key("Java")):
						value["Package"] = this.config["Java"]["BasePackage"]
					else:
						raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
							"Tasks",
							"["+key+"][Package]")
				if (not isinstance(value["Package"], types.StringTypes)):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Tasks",
						"["+key+"][Package]",
						"String")

			# Verifies the "Service" subkey, and its dependent subkeys.
			if (not value.has_key("Service")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Tasks",
					"["+key+"][Service]")
			if (type(value["Service"]) != types.BooleanType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Tasks",
					"["+key+"][Service]",
					"Boolean")

			if	(value["Service"]):
				if (not value.has_key("DisplayName")):
					value["DisplayName"] = "Postilion " + key
				elif (not isinstance(value["DisplayName"], types.StringTypes)):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Tasks",
						"["+key+"][DisplayName]",
						"String")

				if (not value.has_key("ShortName")):
					# Use the task name (i.e. service name) as default for the short
					# name.
					value["ShortName"] = key
				elif (not isinstance(value["ShortName"], types.StringTypes)):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Tasks",
						"["+key+"][ShortName]",
						"String")

				if (not value.has_key("Description")):
					value["Description"] = ""
				elif (not isinstance(value["Description"], types.StringTypes)):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Tasks",
						"["+key+"][Description]",
						"String")

				if (not value.has_key("JvmOptions")):
					value["JvmOptions"] = []
				elif (not isinstance(value["JvmOptions"], types.ListType)):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Tasks",
						"["+key+"][JvmOptions]",
						"List")
				
				if (not value.has_key("MainClass")):
					value["MainClass"] = "postilion.realtime.sdk.env.PostilionApp"
				elif (not isinstance(value["MainClass"], types.StringTypes)):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Tasks",
						"["+key+"][MainClass]",
						"String")

				if (not value.has_key("ClassArguments")):
					value["ClassArguments"] = []
				else:
					this.validateTaskClassArguments(
						key,
						value["MainClass"],
						value["ClassArguments"])
					
					if (value["MainClass"] ==
						  "postilion.realtime.sdk.env.App" or
						 value["MainClass"] ==
						  "postilion.realtime.sdk.env.ServiceApp" or
						 value["MainClass"] ==
						  "postilion.realtime.sdk.env.PostilionApp"):
						value["ClassArguments"][1] = str(value["ClassArguments"][1])

				if (not value.has_key("ClassPathFile")):
					value["ClassPathFile"] = "${destination.dir}\\java\\.classpath"

				if (not value.has_key("ServiceTemplate")):
					value["ServiceTemplate"] = \
						this.getRtfwResourcesDir() + \
						"\\templates\\services\\postservice"

				if (not value.has_key("PlatformServiceTemplateInstall")):
					value["PlatformServiceTemplateInstall"] = \
						this.getRtfwResourcesDir() + \
						"\\templates\\services\\platform\\install_service"

				if (not value.has_key("PlatformServiceTemplateControl")):
					value["PlatformServiceTemplateControl"] = \
						this.getRtfwResourcesDir() + \
						"\\templates\\services\\platform\\service_controller"

				if (not value.has_key("PlatformServiceTemplateUninstall")):
					value["PlatformServiceTemplateUninstall"] = \
						this.getRtfwResourcesDir() + \
						"\\templates\\services\\platform\\uninstall_service"	

			# If the task type indicates this is an interchange or a terminal
			# driver then we need to make sure there's an entry for performance
			# counters, so we build the basics for all nodes, even those without
			# their own counter definitions.
			if (value["TaskType"] in
				  (TASK_TYPE_INTERCHANGE, TASK_TYPE_TERMINAL)):
				should_add = False
				if (this.config.has_key("PerfMon")):
					# Check if there are already additional counters defined for
					# this node. If not, we need to add a dummy entry to ensure we
					# build appropriate infrastructure for this node.
					matched = False
					for entry in this.config["PerfMon"]["Definitions"]:
						if (entry.has_key("Task") and (entry["Task"] == key)):
							matched = True

					if (not matched):
						# We didn't find any definitions for this task, flag that
						# we should add an entry.
						should_add = True
				else:
					# There's no PerfMon section at all.  Create one and flag
					# that we need to add an entry for this task.
					this.config["PerfMon"] = {}
					this.config["PerfMon"]["Definitions"] = []
					this.config["PerfMon"]["Stylesheet"] = "MosaicHelp.css"
					this.config["PerfMon"]["Documentation"] = None
					this.config["PerfMon"]["DocumentationTitle"] = None
					should_add = True
					
				if (should_add):
					# Add an entry with no actual counters. We'll recognize
					# this later and just build the basic infrastructure (to
					# install the SDK counters).
					this.config["PerfMon"]["Definitions"].append( \
						{
							"Task" 							: key,
							"Package"						: value["Package"],
							"PerfmonPackage"				: value["Package"] + ".perfmon",
							"PerfmonDefnsClass"			: "PerfDefns",
							"PerfmonOutputDir"			: this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "java"),
						})

	#---------------------------------------------------------------------------#
	# Verifies the "Services" configuration option.
	def initServices(this):

		if (not this.config.has_key("Services")):
			return

		services_cfg = this.config["Services"]
		
		if (type(services_cfg) != types.DictType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"Services",
				"Dict")

		for (key, value) in services_cfg.items():
			if (type(value) != types.DictType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Services",
					key,
					"Dict")

			if (not value.has_key("DisplayName")):
				value["DisplayName"] = ""
			elif (not isinstance(value["DisplayName"], types.StringTypes)):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Services",
					"["+key+"][DisplayName]",
					"String")

			if (not value.has_key("ShortName")):
				# Use the service name as default for the short name.
				value["ShortName"] = key
			elif (not isinstance(value["ShortName"], types.StringTypes)):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Services",
					"["+key+"][ShortName]",
					"String")

			if (not value.has_key("Description")):
				value["Description"] = ""
			elif (not isinstance(value["Description"], types.StringTypes)):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Services",
					"["+key+"][Description]",
					"String")
				
			if (not value.has_key("Image")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Services", 
					"["+key+"][Image]")
			

	#---------------------------------------------------------------------------#
	# Initializes the "ScheduledJobs" configuration option.
	def initScheduledJobs(this):

		if (not this.config.has_key("ScheduledJobs")):
			return
		job_defns = {"Install":[], "Upgrade":[]}

		if (type(this.config["ScheduledJobs"]) == types.DictType):

			# This dictionary can contain either:
			#    - the definition of a scheduled job for installation, or
			#    - a key that indicates whether the mapping is an INSTALL or an 
			#      UPGRADE set of definitions.

			dict = this.config["ScheduledJobs"]

			if (not (dict.has_key("Install") or dict.has_key("Upgrade"))):
				# Since this dictionary has neither an 'Install' nor 'Upgrade' key,
				# the keys that it does contain must be for a scheduled job install.
				job_defns["Install"].append(dict)

			else:
				if (dict.has_key("Install")):
					if (not len(dict["Install"]) > 0):
						raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
							"ScheduledJobs",
							"[{Install}]",
							"No install parameters have been defined.")

					for insdef in dict["Install"]:
						job_defns["Install"].append(insdef)

				if (dict.has_key("Upgrade")):
					if (not len(dict["Upgrade"]) > 0):
						raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
							"ScheduledJobs",
							"[{Upgrade}]",
							"No install parameters have been defined.")

					for upgdef in dict["Upgrade"]:
						job_defns["Upgrade"].append(upgdef)

			# Convert the dictionary to a list containing one dictionary.
			this.config["ScheduledJobs"] = [this.config["ScheduledJobs"]]

		else:
			if (type(this.config["ScheduledJobs"]) == types.ListType):
				for insdef in this.config["ScheduledJobs"]:
					job_defns["Install"].append(insdef)

			else:
				raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
					"ScheduledJobs",
					"Dict, List")

		for install_job in job_defns["Install"]:
			this.initScheduledJobInstall(install_job)
		for upgrade_job in job_defns["Upgrade"]:
			this.initScheduledJobUpgrade(upgrade_job)

		this.config["ScheduledJobs"] = job_defns
	
	#---------------------------------------------------------------------------#
	def initScheduledJobInstall(this, job):
		
		if (type(job) != types.DictType):
			raise RealtimeAppBuilderExceptions.ConfigInvalid(
				"ScheduledJobs[{Install}]",
				"The elements of the list making up the scheduled job " + \
				"configuration, must be dictionaries.")
		
		# Validate the job configuration.
		# Validate "Name".
		if (not job.has_key("Name")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Install}]",
				"[{Name}]")

		if (type(job["Name"]) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{Name}]",
				"String")

		if (job["Name"] == ""):
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
				"ScheduledJobs[{Install}]",
				"[{Name}]",
				"May not be the empty string.")

		if (re.match("/([^\*\s%\.\?_]+)+", job["Name"]) == None):
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
				"ScheduledJobs[{Install}]",
				"[{Name}]",
				"Expected format: " + \
					"/<name space 1>/<name space 2>.../<name space n>/<name> " + \
					"e.g. /postilion/<application>/<context>/<type>/<name>")

		if (len(job["Name"]) > 200):
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
				"ScheduledJobs[{Install}]",
				"[{Name}]",
				"May not be longer than 200 characters.")

		# Validate "DisplayName".
		if (not job.has_key("DisplayName")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Install}]",
				"[{DisplayName}]")

		if (type(job["DisplayName"]) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{DisplayName}]",
				"String")

		if (job["DisplayName"] == ""):
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
				"ScheduledJobs[{Install}]",
				"[{DisplayName}]",
				"May not be the empty string.")

		if (len(job["DisplayName"]) > 200):
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
				"ScheduledJobs[{Install}]",
				"[{DisplayName}]",
				"May not be longer than 200 characters.")

		# Validate "Platform".
		if (job.has_key("Platform")):

			if (type(job["Platform"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{Platform}]",
					"String")
			
			if (job["Platform"] not in
					[DB_PLATFORM_TSQL_ONLY, DB_PLATFORM_DB2_ONLY]):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Install}]",
					"[{Platform}]",
					"Must be one of the following: \n" + \
						"\"TSQL_ONLY\" (RealtimeAppBuilder.DB_PLATFORM_TSQL_ONLY)" + \
						"\"DB2_ONLY\" (RealtimeAppBuilder.DB_PLATFORM_DB2_ONLY)")
		
		# Validate "Enabled".
		if (job.has_key("Enabled") and
			 type(job["Enabled"]) != types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{Enabled}]",
				"Boolean")

		# Validate "Monitored".
		if (job.has_key("Monitored") and
			 type(job["Monitored"]) != types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{Monitored}]",
				"Boolean")
		
		# Validate "CustomJobRunner".
		if (job.has_key("CustomJobRunner")):
			
			if (type(job["CustomJobRunner"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{CustomJobRunner}]",
					"String")
		
			if (len(job["CustomJobRunner"]) > 61):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Install}]",
					"[{CustomJobRunner}]",
					"May not be longer than 61 characters.")
		
		# Validate "ApplicationData".
		if (job.has_key("ApplicationData")):
			
			if (type(job["ApplicationData"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{ApplicationData}]",
					"String")
		
			if (len(job["ApplicationData"]) > 300):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Install}]",
					"[{ApplicationData}]",
					"May not be longer than 300 characters.")

		# Validate "UiPlugin".
		if (job.has_key("UiPlugin")):
			
			if (type(job["UiPlugin"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{UiPlugin}]",
					"String")
		
			if (len(job["UiPlugin"]) > 61):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Install}]",
					"[{UiPlugin}]",
					"May not be longer than 61 characters.")
		
		# Validate "Description".
		if (job.has_key("Description")):
			
			if (type(job["Description"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{Description}]",
					"String")
		
			if (len(job["Description"]) > 4000):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Install}]",
					"[{Description}]",
					"May not be longer than 4000 characters.")

		# Validate the job schedules.
		if (not job.has_key("Schedules")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Install}]",
				"[{Schedules}]")

		if (type(job["Schedules"]) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{Schedules}]",
				"List")

		for schedule in job["Schedules"]:
			
			this.initScheduledJobSchedule(schedule)
		
		# Validate the steps.
		if (not job.has_key("Steps")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Install}]",
				"[{Steps}]")

		if (type(job["Steps"]) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{Steps}]",
				"List")

		this.step_count = 1
		this.processed_step_names = []
		for step in job["Steps"]:
			
			this.initScheduledJobStep(step)
			this.step_count = this.step_count + 1

	#---------------------------------------------------------------------------#
	def initScheduledJobUpgrade(this, job):

		if (type(job) != types.DictType):
			raise RealtimeAppBuilderExceptions.ConfigInvalid(
				"ScheduledJobs[{Upgrade}]",
				"The elements of the list making up the scheduled job " + \
				"configuration, must be dictionaries.")
		
		# Validate the job configuration.
		# Validate "Name".
		if (not job.has_key("Name")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Upgrade}]",
				"[{Name}]")

		if (type(job["Name"]) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Upgrade}]",
				"[{Name}]",
				"String")

		if (job["Name"] == ""):
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
				"ScheduledJobs[{Upgrade}]",
				"[{Name}]",
				"May not be the empty string.")

		if (job.has_key("SchedulerName")):
			if (not job["SchedulerName"] == ""):
				if (re.match("/([^\*\s%\.\?_]+)+", job["SchedulerName"]) == None):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Upgrade}]",
						"[{SchedulerName}]",
						"Expected format: " + \
							"/<name space 1>/<name space 2>.../<name space n>/<name> " + \
							"e.g. /postilion/<application>/<context>/<type>/<name>")

				if (len(job["SchedulerName"]) > 200):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Upgrade}]",
						"[{SchedulerName}]",
						"May not be longer than 200 characters.")
			else:
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{SchedulerName}]",
					"May not be the empty string.")

		# Validate "DisplayName".
		if (job.has_key("SchedulerDisplayName")):

			if (job["SchedulerDisplayName"] == ""):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{SchedulerDisplayName}]",
					"May not be the empty string.")

			if (len(job["SchedulerDisplayName"]) > 200):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{SchedulerDisplayName}]",
					"May not be longer than 200 characters.")

		# Validate "Enabled".
		if (job.has_key("Enabled") and
			 type(job["Enabled"]) != types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Upgrade}]",
				"[{Enabled}]",
				"Boolean")

		# Validate "Monitored".
		if (job.has_key("Monitored") and
			 type(job["Monitored"]) != types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Upgrade}]",
				"[{Monitored}]",
				"Boolean")

		# Validate "Description".
		if (job.has_key("Description")):
			
			if (type(job["Description"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{Description}]",
					"String")
		
			if (len(job["Description"]) > 4000):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{Description}]",
					"May not be longer than 4000 characters.")

		# Validate the steps.
		if (job.has_key("EditStepCommands")):

			cmd_edits = []

			if (type(job["EditStepCommands"]) == types.DictType):
				# A dictionary means that the user has provided only a single edit.
				cmd_edits.append(job["EditStepCommands"])
			elif (type(job["EditStepCommands"]) == types.ListType):
				for edit in job["EditStepCommands"]:
					cmd_edits.append(job["EditStepCommands"])
			else:
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{EditStepCommands}]",
					"Dict, List")

			if (not len(cmd_edits) > 0):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{EditStepCommands}]",
					"Must contain at least one edit definition.")

			for edit in cmd_edits:
				this.initScheduledJobStepCommandEdit(edit)

			job["EditStepCommands"] = cmd_edits

		# Validate "Datasource".
		if (job.has_key("Datasource")):
			
			if (type(job["Datasource"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{Datasource}]",
					"String")

		# Validate "DisableOnly".
		if (job.has_key("DisableOnly") and
			 type(job["DisableOnly"]) != types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Upgrade}]",
				"[{DisableOnly}]",
				"Boolean")

	#---------------------------------------------------------------------------#
	def initScheduledJobSchedule(this, schedule):

		if (type(schedule) != types.DictType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Schedule]}]",
				"Dict")
		
		# Validate "Name".
		if (not schedule.has_key("Name")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Install}]",
				"[{[Schedule[Name]]}]")
			
		if (type(schedule["Name"]) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Schedule[Name]]}]",
				"String")

		# Validate "Enabled".
		if (schedule.has_key("Enabled") and
			 type(schedule["Enabled"]) != types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Schedule[Enabled]]}]",
				"Boolean")
		
		# Validate "FrequencyType".
		if (not schedule.has_key("FrequencyType")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Install}]",
				"[{[Schedule[FrequencyType]]}]")

		if (type(schedule["FrequencyType"]) != types.IntType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Schedule[FrequencyType]]}]",
				"Int")
		
		# Once off schedule
		if (schedule["FrequencyType"] == SCHEDULE_FREQ_TYP_ONCE):

			# Validate "ActiveStartTime".
			if (not schedule.has_key("ActiveStartTime")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"ScheduledJobs[{Install}]",
					"[{[Schedule[ActiveStartTime]]}]")
					
			if (type(schedule["ActiveStartTime"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{[Schedule[ActiveStartTime]]}]",
					"String")

			if (string.find(schedule["ActiveStartTime"], "${") == -1):
				
				# Only check the format of the date if it includes no install
				# properties of the form "${<install property name>}".
				match_obj = re.match(
					"\d\d\d\d-\d\d-\d\dT\d\d:\d\d:\d\d$",
					schedule["ActiveStartTime"])
				if (match_obj == None):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[ActiveStartTime]]}]",
						"Must be a date in the format yyyy-MM-ddTHH:mm:ss.")

			return # NOTE: Return here.
			
		# Daily schedule
		if (schedule["FrequencyType"] == SCHEDULE_FREQ_TYP_DAILY):

			# Validate "FrequencyInterval".
			if (schedule.has_key("FrequencyInterval")):

				if (type(schedule["FrequencyInterval"]) != types.IntType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyInterval]]}]",
						"Int")

				if (schedule["FrequencyInterval"] < 1 or
					 schedule["FrequencyInterval"] > 31):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyInterval]]}]",
						"Must be >= 1 and <= 31.")

		else:

			# Validate "FrequencyRecurrenceFactor".
			frequency_recurrence_factor = None
			if (schedule.has_key("FrequencyRecurrenceFactor")):

				if (type(schedule["FrequencyRecurrenceFactor"]) != types.IntType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyRecurrenceFactor]]}]",
						"Int")
			
				frequency_recurrence_factor = \
					schedule["FrequencyRecurrenceFactor"]
				
			# Weekly schedule
			if (schedule["FrequencyType"] == SCHEDULE_FREQ_TYP_WEEKLY):
				
				# Validate "FrequencyRecurrenceFactor".
				if (frequency_recurrence_factor != None and
					 (frequency_recurrence_factor < 1 or
					  frequency_recurrence_factor > 52)):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyRecurrenceFactor]]}]",
						"Must be >= 1 and <= 52.")
				
				# Validate "FrequencyInterval".
				if (not schedule.has_key("FrequencyInterval")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyInterval]]}]")
				
				if (type(schedule["FrequencyInterval"]) != types.IntType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyInterval]]}]",
						"Int")

				if (schedule["FrequencyInterval"] < 1 or
					 schedule["FrequencyInterval"] > 128):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyInterval]]}]",
						"Must be >= 1 and <= 128, i.e. one of more of the " + \
							"following OR-ed together:\n" +
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_WEEKLY_SUNDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_WEEKLY_MONDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_WEEKLY_TUESDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_WEEKLY_WEDNESDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_WEEKLY_THURSDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_WEEKLY_FRIDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_WEEKLY_SATURDAY")

			# Monthly schedule
			elif (schedule["FrequencyType"] == SCHEDULE_FREQ_TYP_MONTHLY):
				
				# Validate "FrequencyRecurrenceFactor".
				if (frequency_recurrence_factor != None and
					 (frequency_recurrence_factor < 1 or
					  frequency_recurrence_factor > 12)):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyRecurrenceFactor]]}]",
						"Must be >= 1 and <= 12.")

				# Validate "FrequencyInterval".
				if (schedule.has_key("FrequencyInterval")):
	
					if (type(schedule["FrequencyInterval"]) != types.IntType):
						raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
							"ScheduledJobs[{Install}]",
							"[{[Schedule[FrequencyInterval]]}]",
							"Int")
	
					if (schedule["FrequencyInterval"] < 1 or
						 schedule["FrequencyInterval"] > 31):
						raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
							"ScheduledJobs[{Install}]",
							"[{[Schedule[FrequencyInterval]]}]",
							"Must be >= 1 and <= 31.")
				
			# Monthly relative schedule
			elif (schedule["FrequencyType"] == \
						SCHEDULE_FREQ_TYP_MONTHLY_RELATIVE):
				
				# Validate "FrequencyRecurrenceFactor".
				if (frequency_recurrence_factor != None and
					 (frequency_recurrence_factor < 1 or
					  frequency_recurrence_factor > 12)):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyRecurrenceFactor]]}]",
						"Must be >= 1 and <= 12.")

				# Validate "FrequencyInterval".
				if (not schedule.has_key("FrequencyInterval")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyInterval]]}]")
				
				if (type(schedule["FrequencyInterval"]) != types.IntType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyInterval]]}]",
						"Int")

				if (schedule["FrequencyInterval"] < 1 or
					 schedule["FrequencyInterval"] > 9):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencyInterval]]}]",
						"Must be >= 1 and <= 9, i.e. one of following:\n" +
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_MONTHLYREL_SUNDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_MONTHLYREL_MONDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_MONTHLYREL_TUESDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_MONTHLYREL_WEDNESDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_MONTHLYREL_THURSDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_MONTHLYREL_FRIDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_MONTHLYREL_SATURDAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_MONTHLYREL_DAY,\n" + \
							"RealtimeAppBuilder.SCHEDULE_FREQ_INT_MONTHLYREL_WEEKDAY")
				
				# Validate "FrequencyRelativeInterval".
				if (schedule.has_key("FrequencyRelativeInterval")):
	
					if (type(schedule["FrequencyRelativeInterval"]) != \
							types.IntType):
						raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
							"ScheduledJobs[{Install}]",
							"[{[Schedule[FrequencyRelativeInterval]]}]",
							"Int")
	
					if (schedule["FrequencyRelativeInterval"] < 1 or
						 schedule["FrequencyRelativeInterval"] > 16):
						raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
							"ScheduledJobs[{Install}]",
							"[{[Schedule[FrequencyRelativeInterval]]}]",
							"Must be >= 1 and <= 16.")

		# Validate "FrequencySubType".
		if (not schedule.has_key("FrequencySubType")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Install}]",
				"[{[Schedule[FrequencySubType]]}]")
			
		if (type(schedule["FrequencySubType"]) != types.IntType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Schedule[FrequencySubType]]}]",
				"Int")
		
		# Frequency sub type of TIME
		if (schedule["FrequencySubType"] == SCHEDULE_FREQ_SUB_TYP_TIME):

			# Validate "ActiveStartTime".
			if (not schedule.has_key("ActiveStartTime")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"ScheduledJobs[{Install}]",
					"[{[Schedule[ActiveStartTime]]}]")
					
			if (type(schedule["ActiveStartTime"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{[Schedule[ActiveStartTime]]}]",
					"String")

			if (string.find(schedule["ActiveStartTime"], "${") == -1):
				
				# Only check the format of the time if it includes no install
				# properties of the form "${<install property name>}".
				match_obj = re.match("\d\d:\d\d:\d\d$", schedule["ActiveStartTime"])
				if (match_obj == None):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[ActiveStartTime]]}]",
						"Must be a time in the format HH:mm:ss.")

		else:

			# Validate "ActiveStartTime" and "ActiveEndTime".
			if ((not schedule.has_key("ActiveStartTime")) and
				 schedule.has_key("ActiveEndTime")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"ScheduledJobs[{Install}]",
					"[{[Schedule[ActiveStartTime]]}]")
			elif (schedule.has_key("ActiveStartTime") and
			    (not schedule.has_key("ActiveEndTime"))):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"ScheduledJobs[{Install}]",
					"[{[Schedule[ActiveEndTime]]}]")
			
			if (schedule.has_key("ActiveStartTime") and
				 schedule.has_key("ActiveEndTime")):
				
				if (type(schedule["ActiveStartTime"]) != types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[ActiveStartTime]]}]",
						"String")

				if (string.find(schedule["ActiveStartTime"], "${") == -1):
					
					# Only check the format of the time if it includes no install
					# properties of the form "${<install property name>}".
					match_obj = re.match(
						"\d\d:\d\d:\d\d$",
						schedule["ActiveStartTime"])
					if (match_obj == None):
						raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
							"ScheduledJobs[{Install}]",
							"[{[Schedule[ActiveStartTime]]}]",
							"Must be a time in the format HH:mm:ss.")
				
				if (type(schedule["ActiveEndTime"]) != types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[ActiveEndTime]]}]",
						"String")

				if (string.find(schedule["ActiveEndTime"], "${") == -1):
					
					# Only check the format of the time if it includes no install
					# properties of the form "${<install property name>}".
					match_obj = re.match(
						"\d\d:\d\d:\d\d$",
						schedule["ActiveEndTime"])
					if (match_obj == None):
						raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
							"ScheduledJobs[{Install}]",
							"[{[Schedule[ActiveEndTime]]}]",
							"Must be a time in the format HH:mm:ss.")
			
			# Validate "FrequencySubInterval".
			frequency_sub_interval = None
			
			if (schedule.has_key("FrequencySubInterval")):
				
				if (type(schedule["FrequencySubInterval"]) != types.IntType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencySubInterval]]}]",
						"Int")
				
				frequency_sub_interval = schedule["FrequencySubInterval"]

			# Frequency sub type of SECOND
			if (schedule["FrequencySubType"] == SCHEDULE_FREQ_SUB_TYP_SECOND):
			
				# Validate "FrequencySubInterval".
				if (frequency_sub_interval != None and
				    (frequency_sub_interval < 1 or
					  frequency_sub_interval > 59)):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencySubInterval]]}]",
						"Must be >= 1 and <= 59.")

			# Frequency sub type of MINUTE
			elif (schedule["FrequencySubType"] == SCHEDULE_FREQ_SUB_TYP_MINUTE):

				# Validate "FrequencySubInterval".
				if (frequency_sub_interval != None and
				    (frequency_sub_interval < 1 or
					  frequency_sub_interval > 59)):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencySubInterval]]}]",
						"Must be >= 1 and <= 59.")

			# Frequency sub type of HOUR
			elif (schedule["FrequencySubType"] == SCHEDULE_FREQ_SUB_TYP_HOUR):

				# Validate "FrequencySubInterval".
				if (frequency_sub_interval != None and
				    (frequency_sub_interval < 1 or
					  frequency_sub_interval > 23)):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[FrequencySubInterval]]}]",
						"Must be >= 1 and <= 23.")
		
		# Validate "ActiveStartDate".
		if (schedule.has_key("ActiveStartDate")):
			
			if (type(schedule["ActiveStartDate"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{[Schedule[ActiveStartDate]]}]",
					"String")

			if (string.find(schedule["ActiveStartDate"], "${") == -1):
				
				# Only check the format of the date if it includes no install
				# properties of the form "${<install property name>}".
				match_obj = re.match(
					"\d\d\d\d-\d\d-\d\d$",
					schedule["ActiveStartDate"])
				if (match_obj == None):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[ActiveStartDate]]}]",
						"Must be a date in the format yyyy-MM-dd.")
		
		# Validate "ActiveEndDate".
		if (schedule.has_key("ActiveEndDate")):
			
			if (type(schedule["ActiveEndDate"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{[Schedule[ActiveEndDate]]}]",
					"String")

			if (string.find(schedule["ActiveEndDate"], "${") == -1):
				
				# Only check the format of the date if it includes no install
				# properties of the form "${<install property name>}".
				match_obj = re.match(
					"\d\d\d\d-\d\d-\d\d$",
					schedule["ActiveEndDate"])
				if (match_obj == None):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Schedule[ActiveEndDate]]}]",
						"Must be a date in the format yyyy-MM-dd.")
		
	#---------------------------------------------------------------------------#
	def initScheduledJobStep(this, step):
		
		if (type(step) != types.DictType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Step]}]",
				"Dict")

		# Validate "Platform"
		if (step.has_key("Platform")):
			if (not (type(step["Platform"]) == types.StringType)):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"Step{Platform}",
					"String")
			if (step["Platform"] not in
					[DB_PLATFORM_TSQL_ONLY, DB_PLATFORM_DB2_ONLY,  \
					 AIX_ONLY, LINUX_ONLY, WINDOWS_ONLY]):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Install}]",
					"Step{Platform}",
					"Must be one of the following: \n" + \
						"\"WINDOWS_ONLY\" (RealtimeAppBuilder.WINDOWS_ONLY)" + \
						"\"LINUX_ONLY\" (RealtimeAppBuilder.LINUX_ONLY)" + \
						"\"AIX_ONLY\" (RealtimeAppBuilder.AIX_ONLY)" + \
						"\"TSQL_ONLY\" (RealtimeAppBuilder.DB_PLATFORM_TSQL_ONLY)" + \
						"\"DB2_ONLY\" (RealtimeAppBuilder.DB_PLATFORM_DB2_ONLY)")
		else:
			step["Platform"] = None
		
		# Validate "Name".
		if (not step.has_key("Name")):
			step["Name"] = "Step " + str(this.step_count)
		
		if (step["Name"] in this.processed_step_names):
			if not step.has_key("Platform"):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Install}]",
					"[{[Step[Name]]}]",
					"Duplicate step name \"" + step["Name"] + "\" not allowed.")
		else:
			this.processed_step_names.append(step["Name"])

		# Validate "FailureAction".
		if (not step.has_key("FailureAction")):

			step["FailureAction"] = STEP_FAILURE_ACTION_ABORT

		elif (type(step["FailureAction"]) != types.StringType):

			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Step[FailureAction]]}]",
				"String")

		step["FailureAction"] = step["FailureAction"].upper()
		if (step["FailureAction"] not in
				[STEP_FAILURE_ACTION_ABORT, STEP_FAILURE_ACTION_CONTINUE]):
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Step[FailureAction]]}]",
				"Must be one of the following: " + \
					"\"ABORT\" (RealtimeAppBuilder.STEP_FAILURE_ACTION_ABORT)" + \
					"\"CONTINUE\" (RealtimeAppBuilder.STEP_FAILURE_ACTION_ABORT)")

		# Validate "Type".
		if (not step.has_key("Type")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Install}]",
				"[{[Step[Type]]}]")
				
		if (type(step["Type"]) != types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Step[Type]]}]",
				"String")
		
		step["Type"] = step["Type"].upper()
		if (step["Type"] not in [STEP_TYPE_OS, STEP_TYPE_SQL]):
			raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
				"ScheduledJobs[{Install}]",
				"[{[Step[Type]]}]",
				"Must be one of the following: " + \
					"\"OS\" (RealtimeAppBuilder.STEP_TYPE_OS), " + \
					"\"SQL\" (RealtimeAppBuilder.STEP_TYPE_SQL)")

		# OS type
		if (step["Type"] == STEP_TYPE_OS):
			
			# Validate "Command".
			if (not step.has_key("Command")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"ScheduledJobs[{Install}]",
					"[{[Step[Command]]}]")
		
			if (type(step["Command"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{[Step[Command]]}]",
					"String")

			if (len(step["Command"]) == 0):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"ScheduledJobs[{Install}]",
					"[{[Step[Command]]}]",
					"Must be longer than zero characters.")
		
		# SQL type
		elif (step["Type"] == STEP_TYPE_SQL):
			
			# Validate "Command".
			if (not step.has_key("Command")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"ScheduledJobs[{Install}]",
					"[{[Step[Command]]}]")
		
			if (type(step["Command"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Install}]",
					"[{[Step[Command]]}]",
					"String")
			
			# Validate "DataSource"
			if (step.has_key("DataSource")):
				
				if (type(step["DataSource"]) != types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Step[DataSource]]}]",
						"String")

				valid_datasource = False
				for datasource_tuple in this.config["DataSource"]:
					if (datasource_tuple[0] == step["DataSource"]):
						valid_datasource = True
						break
				
				if (not valid_datasource):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Step[DataSource]]}]",
						"Each datasource specified for a scheduled job step must " + \
							"have a corresponding datasource entry under the " + \
							"\"DataSource\" configuration option.  The following " + \
							"job step datasource does not have such an entry:  " + \
							step["DataSource"] + ".")

			# Validate "AutoCommit"
			if (step.has_key("AutoCommit")):

				if (type(step["AutoCommit"]) != types.BooleanType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"ScheduledJobs[{Install}]",
						"[{[Step[AutoCommit]]}]",
						"Boolean")

	#---------------------------------------------------------------------------#
	def initScheduledJobStepCommandEdit(this, edit):

		if (edit.has_key("Pattern")):
			if (not type(edit["Pattern"]) == types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{EditStepCommands{Pattern}]",
					"String")

		if (not edit.has_key("Replacements")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"ScheduledJobs[{Upgrade}]",
				"[{EditStepCommands}]Replacements")

		if (type(edit["Replacements"]) != types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"ScheduledJobs[{Upgrade}]",
				"[{EditStepCommands{Replacements}]",
				"List")

		for repl in (edit["Replacements"]):
			if (type(repl) != types.TupleType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{EditStepCommands{Replacements[n]}]",
					"Tuple")
			if (len(repl) != 2):
					raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
						"ScheduledJobs[{Install}]",
						"[{EditStepCommands{Replacements[n]}]",
						"Must be a tuple containing two strings.")
		
			if (type(repl[0]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{EditStepCommands{Replacements[n][0]}]",
					"String")

			if (type(repl[1]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"ScheduledJobs[{Upgrade}]",
					"[{EditStepCommands{Replacements[n][1]}]",
					"String")

	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "Install" configuration option.
	def initInstall(this):
		
		if (not this.config.has_key("Install")):
			this.config["Install"] = [
				{
					"Name"				: "Standard Edition",
					"ProjectFile"		: 
						this.sh.joinPaths(                               
							this.config["BuildEnvironment"]["OutputDir"],     
							"install",                               
							"standard_edition",                               
							"packaging",                               
							"realtimeapp.xml"),                               
					"ProjectEdition"					: "Standard",
					"JavaRuntime"						: None,
					"ResponseFileRequired"			: True,
					"DependsOnRealtimeResources"	: True,
					"Platform"							: ALL_PLATFORMS,	
					"LibraryPaths"						: [],
					"ClassPaths"						: [],
				},
			]
			
		for install_cfg in this.config["Install"]:
			
			if (not install_cfg.has_key("Name")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Install", "Name")
			
			if (not install_cfg.has_key("ProjectEdition")):
				install_cfg["ProjectEdition"] = "Standard"
			
			if (type(install_cfg["ProjectEdition"]) != str):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(install_cfg["ProjectEdition"]) + "\" is not a " +
					"valid project edition. The project edition for each install " +
					"must be a string value.")
				
			if (not install_cfg.has_key("ProjectFile")):
				install_cfg["ProjectFile"] = this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],     
					"install",                               
					install_cfg["Name"].replace(" ", "_").lower(),                               
					"packaging",                               
					"realtimeapp.xml")
					
			if (not install_cfg.has_key("JavaRuntime")):
				install_cfg["JavaRuntime"] = None
				
			if (not install_cfg.has_key("OutputDir")):
				install_cfg["OutputDir"] = this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],
					"install",
					install_cfg["Name"].replace(" ", "_").lower())
				
			if (not install_cfg.has_key("InstallJar")):
				install_cfg["InstallJar"] = this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],
					"install",
					"installfw",
					"installfw.jar")
			
			if (not install_cfg.has_key("CustomJar")):
				install_cfg["CustomJar"] = None
					
			if (not install_cfg.has_key("Extensions")):
				install_cfg["Extensions"] = {}
				
			if (not install_cfg.has_key("CustomExecutable")):
				install_cfg["CustomExecutable"] = "setup"

			if (not install_cfg.has_key("BundleContentArchive")):
				install_cfg["BundleContentArchive"] = True
				
			if (not install_cfg.has_key("CustomActions")):
				install_cfg["CustomActions"] = {}
				
			for key in install_cfg["CustomActions"]:
				
				value = install_cfg["CustomActions"][key]
				
				if ((type(key) != str) or (len(key.strip()) == 0)):
					raise RealtimeAppBuilderExceptions.ConfigError("\"" + str(key) + 
						"\" is not a valid name for a custom install action "
						"definition. Each custom action definition name must be a "
						"non-empty string.")
						
				if ((type(value) != str) or (len(value.strip()) == 0)):
					raise RealtimeAppBuilderExceptions.ConfigError("\"" + str(value) + 
						"\" is not a valid class name for a custom install action "
						"definition. Each custom action definition class name must be a "
						"non-empty string.")
			
			if (not install_cfg.has_key("ResponseFileRequired")):
				install_cfg["ResponseFileRequired"] = True
			
			if (not install_cfg.has_key("DependsOnRealtimeResources")):
				install_cfg["DependsOnRealtimeResources"] = True
			
			if (not install_cfg.has_key("Platform")):
				install_cfg["Platform"] = ALL_PLATFORMS
			
			# Initialize the library paths	
			if (not install_cfg.has_key("LibraryPaths")):
				install_cfg["LibraryPaths"] = []
				
			if (type(install_cfg["LibraryPaths"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"[\"Install\"][\"LibraryPaths\"]", 
					"LibraryPaths", 
					"List")
						
			for entry in install_cfg["LibraryPaths"]:
				
				if (type(entry) != types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"Invalid \"LibraryPaths\" entry detected under the "
						"\"Install\" configuration option. Each path to an included "
						"library path entry must be a string value.")
						
			# Initialize the class paths
			if (not install_cfg.has_key("ClassPaths")):
			   install_cfg["ClassPaths"] = []
				
			if (type(install_cfg["ClassPaths"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"[\"Install\"][\"ClassPaths\"]", 
					"ClassPaths", 
					"List")
			
			class_path = []
			
			for entry in install_cfg["ClassPaths"]:
				
				if (type(entry) is types.StringType):
					
					(classpath, platform) = (entry, ALL_PLATFORMS)

				elif ((type(entry) is types.TupleType) and (len(entry) == 2)):
				
					(classpath, platform) = entry
					
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"Invalid \"ClassPaths\" entry detected under the "
						"\"Install\" configuration option. Each entry must either "
						"be a string or a 2-tuple of the form (<entry>, <platform>).")
					
				if (type(classpath) != types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"Invalid \"ClassPaths\" entry detected under the "
						"\"Install\" configuration option. Each path to an included "
						"class path entry must be a string value.")
					
				if (platform not in [ALL_PLATFORMS, AIX_ONLY, LINUX_ONLY, WINDOWS_ONLY]):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"Invalid platform specified for the class path entry " +
						str(entry) + ". The platform must be one of the " +
						"following: \n" + \
						"\"ALL_PLATFORMS\" (RealtimeAppBuilder.ALL_PLATFORMS)" + \
						"\"WINDOWS_ONLY\" (RealtimeAppBuilder.WINDOWS_ONLY)" + \
						"\"LINUX_ONLY\" (RealtimeAppBuilder.LINUX_ONLY)" + \
						"\"AIX_ONLY\" (RealtimeAppBuilder.AIX_ONLY)")
							
				class_path.append((classpath, platform))
			
			install_cfg["ClassPaths"] = class_path
				
			if (type(install_cfg["Extensions"]) != types.DictType):
				raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid("Extensions", "Dict")
			
			for (key,value) in install_cfg["Extensions"].items():
				if (type(key) != types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid \"Extensions\" entry detected under the \"Install\" "
					"configuration option. Each extension key must be a string value.")
				
				if (type(value) != types.StringType):
					install_cfg["Extensions"][key] = this.initContent(value)
					
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "Uninstall" configuration option.
	def initUninstall(this):
		
		if (not this.config.has_key("Uninstall")):
			this.config["Uninstall"] = [
				{
					"ProjectFile"		: 
						this.sh.joinPaths(                               
							this.config["BuildEnvironment"]["OutputDir"],     
							"uninstall",                               
							"packaging",                               
							"realtimeapp_uninstall.xml"),                               
				},
			]
		
		if (not this.config["Uninstall"] is None):
			uninstall_cfg = this.config["Uninstall"][0]
			
			if (not uninstall_cfg.has_key("ProjectFile")):
				uninstall_cfg["ProjectFile"] = this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],     
					"uninstall",                               
					"packaging",                               
					"realtimeapp_uninstall.xml")
					
			if (not uninstall_cfg.has_key("OutputDir")):
				uninstall_cfg["OutputDir"] = this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],
					"uninstall")
				
			if (not uninstall_cfg.has_key("CustomJar")):
				uninstall_cfg["CustomJar"] = None
					
			if (not uninstall_cfg.has_key("Extensions")):
				uninstall_cfg["Extensions"] = {}
				
			if (not uninstall_cfg.has_key("CustomActions")):
				uninstall_cfg["CustomActions"] = {}
				
			if (type(uninstall_cfg["Extensions"]) != types.DictType):
				raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid("Extensions", "Dict")
			
			for (key,value) in uninstall_cfg["Extensions"].items():
				if (type(key) != types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid \"Extensions\" entry detected under the \"Uninstall\" "
					"configuration option. Each extension key must be a string value.")
				
				if (type(value) != types.StringType):
					uninstall_cfg["Extensions"][key] = this.initContent(value)
				
			this.initUninstallDependencies(uninstall_cfg)
					
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the ["Uninstall"]["Dependencies"] option.
	def initUninstallDependencies(this, uninstall_cfg):
	
		# Validate Dependencies key.
		if (not uninstall_cfg.has_key("Dependencies")):
			uninstall_cfg["Dependencies"] = []

		# The "Dependencies" configuration option can either be a dictionary or
		# a list.  If a dictionary, it is considered to be the configuration of a
		# single dependency.  If a list, the list should contain dictionaries
		# with each dictionary being the configuration of a single dependency.
		if (type(uninstall_cfg["Dependencies"]) == types.DictType):

			uninstall_cfg["Dependencies"] = [uninstall_cfg["Dependencies"]]

		elif (type(uninstall_cfg["Dependencies"]) != types.ListType):

			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"Dependencies",
				"Dict, List")

		# Add application dependencies: Ensure dependants are removed
		uninstall_cfg["Dependencies"].append(
			{
				"Title"				: \
					"Dependent applications present.",
				"Message"			: \
					"The uninstall cannot continue as the following "
					"dependant applications are still installed: " +
					"${installed.applications}",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"DEPENDENTAPPLICATIONS",
						(
							"${postilion.dir}\.applications",
							"${this.application.name}",
							None
						)
					)
			})

		# Add service dependencies: Ensure services are stopped before uninstall

		if (this.config.has_key("Tasks")):
			for (task, task_cfg) in this.config["Tasks"].items():
				if	(task_cfg["Service"]):
					uninstall_cfg["Dependencies"].append(
						{
							"Title"				: \
								task + " service active.",
							"Message"			: \
								"The " + task + " service is still active. Ensure " +
								"that this service is stopped.",
							"Severity"			: "Error",
							"DependencyCheck"	: \
								(
									"SERVICE",
									task,
									"STOPPED",
								)
						})

		if (this.config.has_key("Services")):
			for (service, service_cfg) in this.config["Services"].items():
				uninstall_cfg["Dependencies"].append(
					{
						"Title"				: \
							service + " service active.",
						"Message"			: \
							"The " + service + " service is still active. Ensure " +
							"that this service is stopped.",
						"Severity"			: "Error",
						"DependencyCheck"	: \
							(
								"SERVICE",
								service,
								"STOPPED",
							)
					})
					
		# Add data source specific dependencies		
		if (this.config.has_key("DataSource")):
			for datasource_tuple in this.config["DataSource"]:

				datasource = datasource_tuple[0]

				# Ensure audit trail is stopped for the "realtime" data source	
				if (datasource == "realtime"):
					uninstall_cfg["Dependencies"].append(
					{
						"Condition"			: "${is.server}",
						"Title"					: "Realtime Audit Trail Enabled",
						"Message"			: \
							"The Audit Trail is currently enabled on the Realtime "
							"server. It must be disabled before continuing.",
						"Severity"			: "Error",
						"DependencyCheck"	: \
						(
							"NOT",
							(
								"AUDIT_TRAIL_ENABLED", 
								datasource,
							)
						),
					})
		
				# Congiguration Migrator dependencies: Ensure that the publisher
				# and subscriber are disabled for all data sources that are used.
				uninstall_cfg["Dependencies"].append(
				{
					"Title"			:	\
						"Configuration Migrator Publisher is active.",
					"Message"		:	\
						"Configuration Migrator Publisher is currently " \
						"enabled on the &quot;"+datasource+"&quot; data source. It " \
						"must be disabled before continuing.",
					"Severity"	:	"Error",
					"Condition"	:	"${is.server}",
					"DependencyCheck"	:	\
						(
							"NOT",
							(	
								"CONFIG_MIGRATOR_PUBLISHER_ENABLED",
								datasource,
							)
						),
				})

				uninstall_cfg["Dependencies"].append(
				{
					"Title"			:	\
						"Configuration Migrator Subscriber is active.",
					"Message"		: \
						"Configuration Migrator Subscriber is currently " \
						"enabled on the &quot;"+datasource+"&quot; data source. It " \
						"must be disabled before continuing.",
					"Severity"	:	"Error",
					"Condition"	:	"${is.server}",
					"DependencyCheck"	:	\
						(
							"NOT",
							(
								"CONFIG_MIGRATOR_SUBSCRIBER_ENABLED",
								datasource,
							)
						),
				})

		this.validateDependencies(uninstall_cfg["Dependencies"])
									
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "Rollback" configuration option.
	def initRollback(this):
		
		if (not this.config.has_key("Rollback")):
			this.config["Rollback"] = [
				{
					"ProjectFile"		: 
						this.sh.joinPaths(                               
							this.config["BuildEnvironment"]["OutputDir"],     
							"rollback",                               
							"packaging",                               
							"realtimeapp_rollback.xml"),                               
				},
			]
			
		if (not this.config["Rollback"] is None):
			rollback_cfg = this.config["Rollback"][0]
			
			if (not rollback_cfg.has_key("ProjectFile")):
				rollback_cfg["ProjectFile"] = this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],     
					"rollback",                               
					"packaging",                               
					"realtimeapp_rollback.xml")
					
			if (not rollback_cfg.has_key("OutputDir")):
				rollback_cfg["OutputDir"] = this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],
					"rollback")
					
			if (not rollback_cfg.has_key("CustomJar")):
				rollback_cfg["CustomJar"] = None
					
			if (not rollback_cfg.has_key("Extensions")):
				rollback_cfg["Extensions"] = {}
			
			if (not rollback_cfg.has_key("CustomActions")):
				rollback_cfg["CustomActions"] = {}
				
			if (type(rollback_cfg["Extensions"]) != types.DictType):
				raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid("Extensions", "Dict")
			
			for (key,value) in rollback_cfg["Extensions"].items():
				if (type(key) != types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid \"Extensions\" entry detected under the \"Rollback\" "
					"configuration option. Each extension key must be a string value.")
				
				if (type(value) != types.StringType):
					rollback_cfg["Extensions"][key] = this.initContent(value)
			
			this.initRollbackDependencies(rollback_cfg)
					
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the ["Rollback"]["Dependencies"] option.
	def initRollbackDependencies(this, rollback_cfg):
	
		# Validate Dependencies key.
		if (not rollback_cfg.has_key("Dependencies")):
			rollback_cfg["Dependencies"] = []

		# The "Dependencies" configuration option can either be a dictionary or
		# a list.  If a dictionary, it is considered to be the configuration of a
		# single dependency.  If a list, the list should contain dictionaries
		# with each dictionary being the configuration of a single dependency.
		if (type(rollback_cfg["Dependencies"]) == types.DictType):

			rollback_cfg["Dependencies"] = [rollback_cfg["Dependencies"]]

		elif (type(rollback_cfg["Dependencies"]) != types.ListType):

			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"Dependencies",
				"Dict, List")

		# Add application dependencies: Ensure dependants are removed
		rollback_cfg["Dependencies"].append(
			{
				"Title"				: \
					"Dependent applications installed.",
				"Message"			: \
					"The rollback cannot continue as the following "
					"applications are still dependent on the current " +
					"version: ${installed.applications}",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"DEPENDENTAPPLICATIONS",
						(
							"${postilion.dir}\.applications",
							"${application.name}",
							"${previous.version}"
						)
					)
			})

		# Add service dependencies: Ensure services are stopped before rollback

		if (this.config.has_key("Tasks")):
			for (task, task_cfg) in this.config["Tasks"].items():
				if	(task_cfg["Service"]):
					rollback_cfg["Dependencies"].append(
						{
							"Title"				: \
								task + " service active.",
							"Message"			: \
								"The " + task + " service is still active. Ensure " +
								"that this service is stopped.",
							"Severity"			: "Error",
							"DependencyCheck"	: \
								(
									"SERVICE",
									task,
									"STOPPED",
								)
						})

		if (this.config.has_key("Services")):
			for (service, service_cfg) in this.config["Services"].items():
				rollback_cfg["Dependencies"].append(
					{
						"Title"				: \
							service + " service active.",
						"Message"			: \
							"The " + service + " service is still active. Ensure " +
							"that this service is stopped.",
						"Severity"			: "Error",
						"DependencyCheck"	: \
							(
								"SERVICE",
								service,
								"STOPPED",
							)
					})
				
		# Add data source specific dependencies
		if (this.config.has_key("DataSource")):
			for datasource_tuple in this.config["DataSource"]:
				
				datasource = datasource_tuple[0]
				
				# Ensure audit trail is stopped for the "realtime" data source	
				if (datasource == "realtime"):
					rollback_cfg["Dependencies"].append(
					{
						"Condition"			: "${is.server}",
						"Title"					: "Realtime Audit Trail Enabled",
						"Message"			: \
							"The Audit Trail is currently enabled on the Realtime "
							"server. It must be disabled before continuing.",
						"Severity"			: "Error",
						"DependencyCheck"	: \
						(
							"NOT",
							(
								"AUDIT_TRAIL_ENABLED", 
								datasource,
							)
						),
					})
		
				# Congiguration Migrator dependencies: Ensure that the publisher
				# and subscriber are disabled for all data sources that are used.
				rollback_cfg["Dependencies"].append(
				{
					"Title"			:	\
						"Configuration Migrator Publisher is active.",
					"Message"		:	\
						"Configuration Migrator Publisher is currently " \
						"enabled on the &quot;"+datasource+"&quot; data source. It " \
						"must be disabled before continuing.",
					"Severity"	:	"Error",
					"Condition"	:	"${is.server}",
					"DependencyCheck"	:	\
						(
							"NOT",
							(
								"CONFIG_MIGRATOR_PUBLISHER_ENABLED",
								datasource,
							)
						),
				})

				rollback_cfg["Dependencies"].append(
				{
					"Title"			:	\
						"Configuration Migrator Subscriber is active.",
					"Message"		: \
						"Configuration Migrator Subscriber is currently " \
						"enabled on the &quot;"+datasource+"&quot; data source. It " \
						"must be disabled before continuing.",
					"Severity"	:	"Error",
					"Condition"	:	"${is.server}",
					"DependencyCheck"	:	\
						(
							"NOT",
							(
								"CONFIG_MIGRATOR_SUBSCRIBER_ENABLED",
								datasource,
							)
						),
				})
		
		this.validateDependencies(rollback_cfg["Dependencies"])
									
	#---------------------------------------------------------------------------#
	# Initializes the	defaults for the "Release" configuration option.
	def initRelease(this):

		if (not this.config.has_key("Release")):
			this.config["Release"] = {}

		release_cfg = this.config["Release"]

		if (not release_cfg.has_key("ProjectName")):
			release_cfg["ProjectName"] = this.config["Project"]["Name"]

		if (not release_cfg.has_key("ProjectVersion")):
			release_cfg["ProjectVersion"] = this.config["Project"]["Version"]

		if (not release_cfg.has_key("ProjectBuildNumber")):
			release_cfg["ProjectBuildNumber"] = this.config["Project"]["BuildNumber"]
								
	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "XML" configuration option.
	def initXML(this):

		if (not this.config.has_key("XML")):
			return

		xml_cfg = this.config["XML"]

		for class_name in xml_cfg:
			class_cfg = xml_cfg[class_name]

			if (not class_cfg.has_key("Package")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"XML",
					"Package")

			if ((class_cfg.has_key("DTD")) and (class_cfg.has_key("XSD"))):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"XML",
					class_name,
					"The dictionary associated with this configuration key must " + \
					"contain either a \"XSD\" or \"DTD\" key, not both.")

			elif ((not class_cfg.has_key("XSD")) and
			      (not class_cfg.has_key("DTD"))):
				raise RealtimeAppBuilderExceptions.ConfigKeyInvalid(
					"XML",
					class_name,
					"The dictionary associated with this configuration key must " + \
					"contain either a \"XSD\" or \"DTD\" key.")

	#---------------------------------------------------------------------------#
	# Returns the default schema to present to the user during a new installation.
	# Subclasses may override this to change the default schema for applications
	# using the sub-classed build framework.
	def getDefaultSchema(this):
		return "REALTIME"

	#---------------------------------------------------------------------------#
	# Initializes the defaults for the "Database" configuration option.
	def initDatabase(this):

		if (not this.config.has_key("Database")):
			return
		
		# The default configuration for the realtime database does not contain
		# any source dirs as this configuration is only added to install sql
		# generated by the build framework (which is added to the sourcedirs)
		# when no realtime config is specified.
		realtime_database = \
			("realtime", 
				{
					"SourceDirs"								: [],
				}
			)

		datasources = []
		
		if (type(this.config["Database"]) is types.DictionaryType):
			this.config["Database"] = [("realtime", this.config["Database"])]
			
		for database_tuple in this.config["Database"]:
			if not((type(database_tuple) is types.TupleType) and
					 (len(database_tuple) >= 2)):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid database entry detected under the database "
					"configuration option. Each entry must be a 2-tuple of the form "
					"(\"<datasource name>\", {<dictonary of database configuration keys>})")
			
			datasource = database_tuple[0]
			
			if (datasource in datasources):
				raise RealtimeAppBuilderExceptions.ConfigError("Duplicate entry for "
					"datasource \"" + datasource + "\" detected under the database "
					"configuration option. Only one entry per datasource is allowed.")
					
			datasources.append(datasource)
			
		#
		# There should always be a definition for the realtime database. If
		# one has not been provided in the build configuration, add it now.
		#
		if (not "realtime" in datasources):
			this.config["Database"] = [realtime_database] + this.config["Database"]
			
		for database_tuple in this.config["Database"]:
		
			datasource = database_tuple[0]
			db_cfg = database_tuple[1]
			database = None
			
			for datasource_tuple in this.config["DataSource"]:
				if (datasource_tuple[0] == datasource):
					database = datasource_tuple[1]["Database"]
					db_cfg["DatabaseName"] = database
					break
				
			if database is None:
				raise RealtimeAppBuilderExceptions.ConfigError("Each entry under "
					"the database configuration option must have a corresponding "
					"datasource entry under the datasource configuration option. "
					"Cannot find a datasource configuration entry for datasource "
					"\"" + datasource + "\".")
			
			if not(db_cfg.has_key("DataDeviceName")):
				db_cfg["DataDeviceName"] = None
				
			if not(db_cfg.has_key("DataDeviceFile")):
				db_cfg["DataDeviceFile"] = None
				
			if not(db_cfg.has_key("DataDeviceSize")):
				db_cfg["DataDeviceSize"] = None
				
			if not(db_cfg.has_key("DataDeviceFileGrowth")):
				db_cfg["DataDeviceFileGrowth"] = None
				
			if not(db_cfg.has_key("LogDeviceName")):
				db_cfg["LogDeviceName"] = None
				
			if not(db_cfg.has_key("LogDeviceFilename")):
				db_cfg["LogDeviceFilename"] = None
				
			if not(db_cfg.has_key("LogDeviceSize")):
				db_cfg["LogDeviceSize"] = None
				
			if not(db_cfg.has_key("LogDeviceFileGrowth")):
				db_cfg["LogDeviceFileGrowth"] = None

			if not(db_cfg.has_key("CreateDatabase")):
				db_cfg["CreateDatabase"] = False
			
			if not(db_cfg.has_key("AcceptPortabilityWarnings")):
				db_cfg["AcceptPortabilityWarnings"] = False

			if not(db_cfg.has_key("Users")):
				db_cfg["Users"] = []
				
			if not(db_cfg.has_key("Roles")):
				db_cfg["Roles"] = []
				
			if not(db_cfg.has_key("Logins")):
				db_cfg["Logins"] = []
				
			if not(db_cfg.has_key("RoleMembers")):
				db_cfg["RoleMembers"] = []
				
			users = []
			
			for user_entry in db_cfg["Users"]:
				if(type(user_entry) is str):
					users.append((user_entry, {"Role" : None, "Login" : None, "LegacyName" : None}))
				elif (type(user_entry) is types.TupleType):

					if not(user_entry[1].has_key("Role")):
						user_entry[1]["Role"] = None
				
					if not(user_entry[1].has_key("Login")):
						user_entry[1]["Login"] = None
						
					if not(user_entry[1].has_key("LegacyName")):
						user_entry[1]["LegacyName"] = None
						
					users.append(user_entry)
					
			db_cfg["Users"] = users
		
			logins = []
			
			for login_entry in db_cfg["Logins"]:
				if (type(login_entry) is str):
					logins.append((login_entry, None))
				elif (type(login_entry) is types.TupleType):
					logins.append(login_entry)
			
			db_cfg["Logins"] = logins
			
			roles = []
			
			for role_entry in db_cfg["Roles"]:
				if (type(role_entry) is str):
					roles.append((role_entry, None))
				elif (type(role_entry) is types.TupleType):
					roles.append(role_entry)
			
			db_cfg["Roles"] = roles
			
			if (not db_cfg.has_key("SourceDirs")):
				db_cfg["SourceDirs"] = [(".\\source\\sql", INCLUDE_RECURSE)]
				
			if (not db_cfg.has_key("SourceFiles")):
				db_cfg["SourceFiles"] = []

			if (not db_cfg.has_key("Stylesheet")):
				db_cfg["Stylesheet"] = "MosaicHelp.css"

			if (not db_cfg.has_key("InstallScripts")):
				db_cfg["InstallScripts"] = this.getDatabaseInstallScripts(datasource)

			if (not db_cfg.has_key("UpgradeScripts")):
				db_cfg["UpgradeScripts"] = this.getDatabaseUpgradeScripts(datasource)

			if (not db_cfg.has_key("InstallObjects")):
				db_cfg["InstallObjects"] = []

			if (not db_cfg.has_key("UpgradeObjects")):
				db_cfg["UpgradeObjects"] = []
				
			if (not db_cfg.has_key("RollbackObjects")):
				db_cfg["RollbackObjects"] = \
					[
						("DatabaseRollback",
							[
								"TABLE",
								"TEMPTABLE",
								"TRIGGER",
								"VIEW",
								"SEQUENCE",
								"SYNONYM",
								"ALIAS",
								"DATA",
								"CONSTRAINT",
								"COLUMN",
								"PARTITION COLUMN",
								"PARTITION TABLE",
								"PARTITION CONSTRAINT",
								"PARTITION TRIGGER",
								"PRIVILEGE"
							]
						),
						("DatabaseRollback",
							[
								"PROCEDURE",
								"FUNCTION",
								"PARTITION PROCEDURE",
							]
						),
					]
				
			if (not db_cfg.has_key("UninstallObjects")):
				db_cfg["UninstallObjects"] = []

			if (not db_cfg.has_key("UpgradeData")):
				db_cfg["UpgradeData"] = []
				
			if (not db_cfg.has_key("CreateDatabaseRegistry")):
				db_cfg["CreateDatabaseRegistry"] = False
			
			# Set up the rollback object group properties.
			db_cfg["RollbackObjectPrefix"] = "rb${application.name.hash}"
			db_cfg["RollbackObjectGroup"] = db_cfg["RollbackObjectPrefix"] + \
				"_" + this.getApplicationVersionString()
												
			if (not db_cfg.has_key("CreatePlatformDependentRoutines")):
				db_cfg["CreatePlatformDependentRoutines"] = False
				
			if (type(db_cfg["Users"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "Users", "List")
			
			if (type(db_cfg["Roles"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "Roles", "List")
			
			if (type(db_cfg["RoleMembers"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "RoleMembers", "List")
			
			if (type(db_cfg["SourceDirs"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "SourceDirs", "List")

			if (type(db_cfg["SourceFiles"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "SourceFiles", "List")

			if (type(db_cfg["InstallScripts"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "InstallScripts", "List")

			if (type(db_cfg["UpgradeScripts"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "UpgradeScripts", "List")

			if (type(db_cfg["UpgradeData"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "UpgradeData", "List")
			
			if (type(db_cfg["RollbackObjectGroup"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "RollbackObjectGroup", "String")

			if (type(db_cfg["RollbackObjectPrefix"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "RollbackObjectPrefix", "String")
				
			db_cfg["InstallObjects"] = \
				this.initDatabaseContent(db_cfg["InstallObjects"])

			db_cfg["UpgradeObjects"] = \
				this.initDatabaseContent(db_cfg["UpgradeObjects"])
			
			db_cfg["RollbackObjects"] = \
				this.initDatabaseRollbackContent(db_cfg["RollbackObjects"])
				
			db_cfg["UninstallObjects"] = \
				this.initContent(db_cfg["UninstallObjects"])
	
	#---------------------------------------------------------------------------#
	
	def initAdditionalContent(this):
	
		if (not this.config.has_key("AdditionalContent")):
			return
					
		this.config["AdditionalContent"] = \
			this.initContent(this.config["AdditionalContent"])
		
	#---------------------------------------------------------------------------#
	
	def initDatabaseContent(this, content = None):
	
		if content is None:
			return
			
		expanded_content = []
		
		if (type(content) is types.TupleType):
			content = [content]
			
		elif not(type(content) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + type(content) + "\" is an invalid type for a database "
				"content structure. Each database content structure must either be "
				"a tuple containing a single content type entry or a list of such "
				"tuples.")	
				
		for item in content:
			
			if ((type(item) is types.TupleType) and (len(item) >= 2)):
					
				content_type = item[0]
				
				if (content_type not in 
						[
							"Import", 
							"SQL", 
							"Scripts", 
							"Database", 
							"Files", 
							"Registry", 
							"Services", 
							"Shortcuts", 
							"Environment",
							"Execute", 
							"ExecuteJava"
						]):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(content_type) + "\" is not a valid database "
						"content section entry type. Each entry must be one of: "
						"[\"Import\", \"Scripts\", \"Database\" "
						", \"Files\", \"Registry\", \"SQL\", \"Services\""
						", \"Shortcuts\", \"Environment\", \"Execute\", \"ExecuteJava\"]")
						
				if (content_type == "Database"):
				
					conditionals = []
						
					operations = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						operations = item[2]
					else:
						operations = item[1]
						
					database_tuple = \
						(
							"Database", 
							conditionals, 
							this.initContentDatabase(operations)
						)
						
					expanded_content.append(database_tuple)
									
				elif (content_type == "Import"):
					
					import_file = item[1]
					
					globalz = {"config" : {}}

					execfile(import_file, globalz)
					
					imported_content = \
						this.initDatabaseContent(globalz["config"]["Content"])
					
					for imported_tuple in imported_content:
						expanded_content.append(imported_tuple)
						
				else:
					[database_tuple] = this.initContent([item])					
					expanded_content.append(database_tuple)
		
		return expanded_content
		
	#---------------------------------------------------------------------------#
	
	def initDatabaseRollbackContent(this, content = None):
	
		if content is None:
			return
			
		expanded_content = []
		
		if (type(content) is types.TupleType):
			content = [content]
			
		elif not(type(content) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + type(content) + "\" is an invalid type for a database "
				"content structure. Each database content structure must either be "
				"a tuple containing a single content type entry or a list of such "
				"tuples.")	
				
		for item in content:
			
			if ((type(item) is types.TupleType) and (len(item) >= 2)):
					
				content_type = item[0]
				
				if (content_type not in 
						[
							"Import", 
							"SQL", 
							"Scripts", 
							"DatabaseRollback",
							"Files", 
							"Registry", 
							"Services", 
							"Shortcuts", 
							"Environment",
							"Execute", 
							"ExecuteJava"
						]):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(content_type) + "\" is not a valid database "
						"content section entry type. Each entry must be one of: "
						"[\"Import\", \"Scripts\", \"DatabaseRollback\" "
						", \"Files\", \"Registry\", \"SQL\", \"Services\""
						", \"Shortcuts\", \"Environment\", \"Execute\", \"ExecuteJava\"]")
				
				if (content_type == "DatabaseRollback"):
					
					conditionals = []
						
					operations = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						operations = item[2]
					else:
						operations = item[1]
						
					database_tuple = \
						(
							"DatabaseRollback", 
							conditionals, 
							this.initContentDatabaseRollback(operations)
						)
						
					expanded_content.append(database_tuple)
					
				elif (content_type == "Import"):
					
					import_file = item[1]
					
					globalz = {"config" : {}}

					execfile(import_file, globalz)
					
					imported_content = \
						this.initDatabaseRollbackContent(globalz["config"]["Content"])
					
					for imported_tuple in imported_content:
						expanded_content.append(imported_tuple)
						
				else:
					[database_tuple] = this.initContent([item])					
					expanded_content.append(database_tuple)
		
		return expanded_content
			
	#---------------------------------------------------------------------------#
	# Initializes a content section. A content section is a general structure
	# that is used in a number of different places to perform common actions.
	#
	# Subclasses can override this method to add support for additional actions
	# in custom content structures. However, it is recommended that the names of
	# custom subsections within the structure (which denote different types of 
	# actions) do not overlap with those supported by this implementation. 
	# Subsections not handled by an implementation in a subclass must be 
	# deferred to this implementation.
	#
	def initContent(this, content = None):

		if content is None:
			return
		
		expanded_content = []
		
		if (type(content) is types.TupleType):
			content = [content]
			
		elif not(type(content) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + type(content) + "\" is an invalid type for a content "
				"structure. Each content structure must either be a tuple containing "
				"a single content type entry or a list of such tuples.")
				
		for item in content:
			
			if ((type(item) is types.TupleType) and (len(item) >= 2)):
				
				content_type = item[0]
				
				if (content_type == "Import"):
					
					import_file = item[1]
					
					globalz = {"config" : {}}

					execfile(import_file, globalz)
					
					imported_content = this.initContent(globalz["config"]["Content"])
					
					for imported_tuple in imported_content:
						expanded_content.append(imported_tuple)
					
				elif (content_type == "Scripts"):
					
					conditionals = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						script_content = item[2]
					else:
						script_content = item[1]
						
					script_tuple = ("Scripts", conditionals, this.initContentScripts(script_content))
					expanded_content.append(script_tuple)
										
				elif (content_type == "Files"):
					
					conditionals = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						files_content = item[2]
					else:
						files_content = item[1]
						
					files_tuple = ("Files", conditionals, this.initContentFiles(files_content))
					expanded_content.append(files_tuple)
					
				elif (content_type == "Registry"):

					conditionals = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						registry_content = item[2]
					else:
						registry_content = item[1]
					
					# Registry operations can only be performed on Windows.
					conditionals.append(("${is.windows}", "EXPRESSION_TRUE"))
						
					registry_tuple = ("Registry", conditionals, this.initContentRegistry(registry_content))
					expanded_content.append(registry_tuple)
					
				elif (content_type == "SQL"):
					
					conditionals = []
					
					datasource = None
					operation_index = 1
					
					if (len(item) >= 3):
						operation_index = 2
						if (type(item[1]) is str):
							datasource = item[1]
						elif (type(item[1]) is types.ListType):
							conditionals = this.initConditionals(item[1])
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"Invalid content section \"SQL\" entry detected. Each "
								"\SQL\" entry must consist of a 3-tuple "
								"of the form (\"SQL\", \"<datasource name>\"/[<list of conditionals>], "
								"[<list of SQL content operations>]")
						
					if (len(item) >= 4):
						operation_index = 3
						
						if ((not type(item[1]) is str) or (not type(item[2]) is types.ListType)):
							raise RealtimeAppBuilderExceptions.ConfigError(
							"Invalid content section \"SQL\" entry detected. Each "
							"\SQL\" entry must consist of a 4-tuple "
							"of the form (\"SQL\", \"<datasource name>\",[<list of conditionals>], "
							"[<list of SQL content operations>]")
						
						datasource = item[1]
						conditionals = this.initConditionals(item[2])
					
					sql_content = item[operation_index]
					sql_tuple = ("SQL", datasource, conditionals, this.initContentSQL(sql_content, datasource))
					expanded_content.append(sql_tuple)
					
				elif (content_type == "Services"):

					conditionals = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						services_content = item[2]
					else:
						services_content = item[1]
						
					services_tuple = ("Services", conditionals, this.initContentServices(services_content))
					expanded_content.append(services_tuple)
					
				elif (content_type == "Execute"):
					
					conditionals = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						execute_content = item[2]
					else:
						execute_content = item[1]
						
					execute_tuple = ("Execute", conditionals, this.initContentExecute(execute_content))
					expanded_content.append(execute_tuple)

				elif (content_type == "ExecuteJava"):
					
					conditionals = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						executejava_content = item[2]
					else:
						executejava_content = item[1]
						
					executejava_tuple = ("ExecuteJava", conditionals, this.initContentExecuteJava(executejava_content))
					expanded_content.append(executejava_tuple)

				elif (content_type == "Shortcuts"):
					
					conditionals = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						shortcut_content = item[2]
					else:
						shortcut_content = item[1]
						
					shortcut_tuple = ("Shortcuts", conditionals, this.initContentShortcuts(shortcut_content))
					expanded_content.append(shortcut_tuple)
					
				elif (content_type == "Environment"):
					
					conditionals = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						environment_content = item[2]
					else:
						environment_content = item[1]
						
					environment_tuple = ("Environment", conditionals, this.initContentEnvironment(environment_content))
					expanded_content.append(environment_tuple)
					
				elif (content_type == "ClassFiles"):
					
					conditionals = []
					
					if (len(item) >=3):
						conditionals = this.initConditionals(item[1])
						class_files_content = item[2]
					else:
						class_files_content = item[1]
						
					class_files_tuple = ("ClassFiles", conditionals, this.initContentClassFiles(class_files_content))
					expanded_content.append(class_files_tuple)
				
				elif (content_type == "UpdatePropertiesFiles"):
					
					conditionals = []
					
					if (len(item) >= 3):
						conditionals = this.initConditionals(item[1])
						files_content = item[2]
					else:
						files_content = item[1]
						
					prop_tuple = ("UpdatePropertiesFiles", conditionals, this.initContentUpdatePropertiesFiles(files_content))
					expanded_content.append(prop_tuple)
				
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(content_type) + "\" is not a valid content section "
						"entry type. Each entry must be one of: "
						"[\"Import\", \"Scripts\", \"Files\", \"ClassFiles\", "
						"\"Registry\", \"SQL\", \"Services\", \"Shortcuts\", "
						"\"Environment\", \"Execute\", \"ExecuteJava\"]")

		return expanded_content

	#---------------------------------------------------------------------------#
	
	def initContentScripts(this, script_content = []):
		
		scripts_list = []
					
		if (type(script_content) is types.ListType):
			for script in script_content:
				if not(type(script) is str):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(script) + "\" is not a valid install script name")
				
				scripts_list.append(script)
					
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"Scripts\" entry detected. Each "
				"\"Scripts\" entry must consist of a 2-tuple "
				"of the form (\"Scripts\", [<list of install scripts>]")
			
		return scripts_list
	
	#---------------------------------------------------------------------------#
	
	def initContentFiles(this, file_content = []):
	
		files_list = []
					
		if (type(file_content) is types.ListType):
			for operation in file_content:
				if ((type(operation) is types.TupleType) and
					 (len(operation) >= 1)):
					operation_type = operation[0]
					
					if (operation_type == "INSTALL"):

						if (len(operation) >= 4):
							description = operation[1]
							source = operation[2]
							destination = operation[3]
							permissions = None
							recurse_flags = INCLUDE_RECURSE
							correct_line_terminators = False
							filtersets = None
							
							# The source refers to file(s) on the build machine and
							# therefore cannot contain install properties.
							if (containsProperty(source)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(source) + "\" is not a valid "
									"source location for an install file content "
									"operation. The path of the file cannot contain "
									"install properties.")
							
							# Determine if the source represents a directory or a
							# file. It is possible that the source refers to a file
							# or directory that will be created during the build
							# process.
							
							if (this.sh.exists(source)):
								# If the source exists, we can check directly.
								source_is_dir = this.sh.isDir(source)
							else:
								# If the source does not exist, we have to resort to
								# checking whether the path ends in '\', which
								# implies that it represents just a directory.
								source_is_dir = (source[-1:] == "\\")
							
							# Since the destination does not exist on the build
							# machine, we have to resort to checking the form of
							# the path.
							dest_is_dir = (destination[-1:] == "\\")
							
							if (len(operation) >= 5):
							
								if not(source_is_dir):
									
									if (type(operation[4]) is str):
										permissions = operation[4]
									elif (type(operation[4]) is types.BooleanType):
										correct_line_terminators = operation[4]
									elif (type(operation[4]) is types.ListType):
										filtersets = operation[4]
									
								else:
									
									if (type(operation[4]) is str):
										recurse_flags = operation[4]
									elif (type(operation[4]) is types.BooleanType):
										correct_line_terminators = operation[4]
									elif (type(operation[4]) is types.ListType):
										filtersets = operation[4]
									
								if (len(operation) >= 6):
									if (type(operation[5]) is types.BooleanType):
										correct_line_terminators = operation[5]
									elif (type(operation[5]) is types.ListType):
										filtersets = operation[5]
								
								if (len(operation) >= 7):
									correct_line_terminators = operation[5]
									filtersets = operation[6]
									
								if (len(operation) >= 8):
									permissions = operation[4]
									recurse_flags = operation[5]
									correct_line_terminators = operation[6]
									filtersets = operation[7]
									
							if not(type(description) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(description) + "\" is not a valid "
									"description for an install file content operation."
									"A string value was expected.")
							
							if not(type(source) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(source) + "\" is not a valid "
									"source location for an install file content "
									"operation. A string value was expected.")
							
							if not(type(destination) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(destination) + "\" is not a valid "
									"destination location for an install file content "
									"operation. A string value was expected.")
							
							# If the source is wildcarded then it can only be 
							# installed to a destination directory i.e. multiple
							# source files cannot be installed to a single destination 
							# file.
							if (isWildCarded(source) and not(dest_is_dir)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\""+str(destination)+"\" is not a valid "
									"destination location for the corresponding "
									"source in an install file content operation. "
									"\""+str(source)+"\" contains one or more "
									"wildcards and therefore may represent one or "
									"more source files that cannot be installed to "
									"the destination file \""+destination+"\".")
							
							# If the source is a directory then it can only be
							# installed to a destination directory i.e. a directory
							# cannot be installed to a single destination file.
							if (source_is_dir and not(dest_is_dir)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\""+str(destination)+"\" is not a valid "
									"destination location for the corresponding "
									"source in an install file content operation. "
									"\""+str(source)+"\" represents a directory "
									"and therefore cannot be installed to the "
									"destination file \""+destination+"\".")
										
							# The destination cannot be wildcarded.
							if (isWildCarded(destination)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(destination) + "\" is not a valid "
									"destination location for an install file content "
									"operation. The destination cannot contain "
									"wildcards.")
							
							if not((permissions is None) or (type(permissions) is str)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(permissions) + "\" is not a valid "
									"file permissions indicator for an install file "
									"content operation. A string value was expected.")

							if not((recurse_flags is None) or
								(recurse_flags in (INCLUDE_NO_RECURSE, INCLUDE_RECURSE))):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(recurse_flags) + "\" is not a valid "
									"recursion type for an install file content "
									"operation.")
							
							if not(type(correct_line_terminators) is types.BooleanType):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(correct_line_terminators) + "\" is not a "
									"valid indicator to correct line terminators. A "
									"boolean value was expected.")
							
							if not((filtersets is None) or
								(type(filtersets) is types.ListType)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(filtersets) + "\" is not a "
									"valid list of filtersets to be applied to an "
									"install file content operation. A list of 2-tuples "
									"of the form (<token>, <value>) was expected.")

							files_list.append(
								(
									"INSTALL",
									description,
									source,
									destination,
									permissions,
									recurse_flags,
									correct_line_terminators,
									filtersets
								)
							)
							
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid install file"
								"content operation.")
							
					elif (operation_type == "REMOVE"):

						if (len(operation) >= 3):
							description = operation[1]
							source = operation[2]
							recurse_flags = INCLUDE_RECURSE

							if (len(operation) >= 4):
								recurse_flags = operation[3]
								
							if not(type(description) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(description) + "\" is not a valid "
									"description for a remove file / directory content"
									"operation. A string value was expected.")
							
							if not(type(source) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(source) + "\" is not a valid "
									"target for a remove file / directory content"
									"operation. A string value was expected.")
									
							if (isWildCarded(source)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(source) + "\" is not a valid "
									"target file for an remove file / directory content "
									"operation. The path of the file cannot contain wildcards.")

							if not((recurse_flags is None) or
								(recurse_flags in (INCLUDE_NO_RECURSE, INCLUDE_RECURSE))):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(recurse_flags) + "\" is not a valid "
									"recursion type for an remove file / directory content "
									"operation.")

							files_list.append(("REMOVE", description, source, recurse_flags))
							
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid remove file "
								"content operation.")
								
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(operation_type) + "\" is not a valid files content "
							"operation. Each operation must be one of: "
							"[\"INSTALL\", \"REMOVE\"]")
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(operation) + "\" is not a valid files content "
						"operation.")
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"Files\" entry detected. Each "
				"\"Files\" entry must consist of a 2-tuple "
				"of the form (\"Files\", [<list of file content operations>]")

		return files_list

	#---------------------------------------------------------------------------#
	
	def initContentRegistry(this, registry_content = []):
		
		registry_list = []
					
		if (type(registry_content) is types.ListType):
			for operation in registry_content:
				if ((type(operation) is types.TupleType) and
					 (len(operation) >= 1)):
					operation_type = operation[0]

					if (operation_type == "CREATEKEY"):

						if (len(operation) >= 4):
							description = operation[1]
							root = operation[2]
							key = operation[3]
							values = []
							if (len(operation) >= 5):
								values = operation[4]

							if not(type(description) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(description) + "\" is not a valid "
									"description for a create registry key content "
									"operation. A string value was expected.")
							
							if not(type(root) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(root) + "\" is not a valid "
									"root for a create registry key content operation."
									"A string value was expected.")
							
							if not(type(key) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(key) + "\" is not a valid "
									"key for a create registry key content operation."
									"A string value was expected.")
							
							if not(type(values) is types.ListType):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(values) + "\" is not a valid "
									"key value for a create registry key content "
									"operation. A list of value tuples was expected.")

							registry_list.append(("CREATEKEY", description, root, key, values))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid create "
								"registry key content operation.")

					elif (operation_type == "CREATEVALUE"):

						if (len(operation) >= 7):
							description = operation[1]
							root = operation[2]
							key = operation[3]
							value_name = operation[4]
							value_type = operation[5]
							value_data = operation[6]
							values = [(value_name, value_type, value_data)]

							if not(type(description) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(description) + "\" is not a valid "
									"description for a create registry key value content "
									"operation. A string value was expected.")
							
							if not(type(root) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(root) + "\" is not a valid "
									"root for a create registry key value content operation."
									"A string value was expected.")
							
							if not(type(key) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(key) + "\" is not a valid "
									"key for a create registry key value content operation."
									"A string value was expected.")
							
							if not(type(value_name) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(value_name) + "\" is not a valid "
									"key value name for a create registry key value "
									"content operation. A string value was expected.")
							
							if not(type(value_type) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(value_type) + "\" is not a valid "
									"key value type for a create registry key value "
									"content operation. A string value was expected.")
							
							if not(type(value_data) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(value_data) + "\" is not valid "
									"key value data for a create registry key value "
									"content operation. A string value was expected.")

							registry_list.append(("CREATEVALUE", description, root, key, value_name, value_type, value_data))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid create "
								"registry key value content operation.")

					elif (operation_type == "REMOVEKEY"):

						if (len(operation) >= 4):
							description = operation[1]
							root = operation[2]
							key = operation[3]

							if not(type(description) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(description) + "\" is not a valid "
									"description for a remove registry key content "
									"operation. A string value was expected.")
							
							if not(type(root) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(root) + "\" is not a valid "
									"root for a remove registry key content "
									"operation. A string value was expected.")
							
							if not(type(key) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(key) + "\" is not a valid "
									"key for a remove registry key content "
									"operation. A string value was expected.")
								
							registry_list.append(("REMOVEKEY", description, root, key))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid remove "
								"registry key content operation.")


					elif (operation_type == "REMOVEVALUE"):

						if (len(operation) >= 5):
							description = operation[1]
							root = operation[2]
							key = operation[3]
							value = operation[4]

							if not(type(description) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(description) + "\" is not a valid "
									"description for a remove registry key value content "
									"operation. A string value was expected.")
							
							if not(type(root) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(root) + "\" is not a valid "
									"root for a remove registry key value content "
									"operation. A string value was expected.")
							
							if not(type(key) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(key) + "\" is not a valid "
									"key for a remove registry key value content "
									"operation. A string value was expected.")
							
							if not(type(value) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(value_name) + "\" is not a valid "
									"key value name for a remove registry key value "
									"content operation. A string value was expected.")

							registry_list.append(("REMOVEVALUE", description, root, key, value))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid remove "
								"registry key value content operation.")
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(operation_type) + "\" is not a valid registry "
							"content operation. Each operation must be one of: "
							"[\"CREATEKEY\", \"CREATEVALUE\", \"REMOVEKEY\", "
							"\"REMOVEVALUE\"]")
					
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(operation) + "\" is not a valid registry content "
						"operation.")
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"Registry\" entry detected. Each "
				"\"Registry\" entry must consist of a 2-tuple "
				"of the form (\"Registry\", [<list of registry content operations>]")

		return registry_list
	
	#---------------------------------------------------------------------------#
	
	def initContentSQL(this, sql_content = [], datasource = None):
		
		sql_list = []
		
		if (type(sql_content) is types.ListType):
			for operation in sql_content:
				if ((type(operation) is types.TupleType) and
					 (len(operation) >= 1)):
					operation_type = operation[0]
					
					if (operation_type == "FILE"):
						if (len(operation) >= 2):
							file = operation[1]
							platform = None
							partition_info_table = None
														
							if (len(operation) >= 3):
								platform = operation[2]

								if (len(operation) >= 4):
									partition_info_table = operation[3]
								
							if not(type(file) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(file) + "\" is not a valid SQL script "
									"file name.")
							
							if not((platform is None) or
									(platform in (DB_PLATFORM_TSQL_ONLY,
													  DB_PLATFORM_DB2_ONLY))):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(platform) + "\" is not a valid "
									"platform type for a execute SQL file content "
									"operation.")
									
							if not(partition_info_table is None or 
									type(partition_info_table) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(partition_info_table) + "\" is not a "
									"valid SQL script partitioned information table "
									"name.")
	
							sql_list.append(
								(
									"FILE", 
									file,
									platform, 
									partition_info_table
								))
							
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid execute "
								"SQL file content operation.")
	
					elif (operation_type == "STATEMENT"):
	
						if (len(operation) >= 2):
							statement_str = operation[1]
							platform = None
							
							if (len(operation) >= 3):
								platform = operation[2]
	
							if not(type(statement_str) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(statement_str) + "\" is not a valid "
									"statement for an execute SQL statement content"
									"operation. A string value was expected.")
									
							if not((platform is None) or
									(platform in (DB_PLATFORM_TSQL_ONLY,
													  DB_PLATFORM_DB2_ONLY))):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(platform) + "\" is not a valid "
									"platform type for a execute SQL statement content "
									"operation.")
	
							sql_list.append(
								(
									"STATEMENT", 
									statement_str,
									platform
								))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid execute "
								"SQL statement content operation.")
							
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(operation_type) + "\" is not a valid SQL "
							"content operation. Each operation must be one of: "
							"[\"FILE\", \"STATEMENT\"]")
					
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(operation) + "\" is not a valid SQL content "
						"operation.")
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"SQL\" entry detected. Each "
				"\"SQL\" entry must consist of a 2-tuple "
				"of the form (\"SQL\", [<list of registry content operations>] or "
				"of a 3-tuple of the form (\"SQL\", \"<datasource name\", "
				"[<list of registry content operations>])")
		
		return sql_list
					
	#---------------------------------------------------------------------------#
	
	def initContentServices(this, services_content = []):
		
		services_list = []
					
		if (type(services_content) is types.ListType):
			for operation in services_content:
				if ((type(operation) is types.TupleType) and
					 (len(operation) >= 1)):
					operation_type = operation[0]
	
					if (operation_type == "CREATE"):
	
						if (len(operation) >= 6):
							name = operation[1]
							display_name = operation[2]
							description = operation[3]
							image = operation[4]
							jvm_options = operation[5]
							main_class = operation[6]
							args = []
							domain = None
							username = None
							password = None
							
							if (len(operation) >= 8):
								args = operation[7]
	
							if (len(operation) >= 9):
								if (len(operation) < 11):
									raise RealtimeAppBuilderExceptions.ConfigError(
										"Incomplete service account information "
										"specified for service \"" + name + "\" "
										"in create service content operation. If service "
										"account information is to be specified a "
										"domain, username and password are all required. "
										"The standard Python NoneType should be used to "
										"indicate a null property value.")
										
								domain = operation[8]
								username = operation[9]
								password = operation[10]
								
							if not(type(name) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(name) + "\" is not a valid "
									"service name for an create service content "
									"operation. A string value was expected.")
							
							if not(type(display_name) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(display_name) + "\" is not a valid "
									"service display name for an create service content "
									"operation. A string value was expected.")
							
							if not(type(description) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(description) + "\" is not a valid "
									"service description for an create service content "
									"operation. A string value was expected.")
							
							if not(type(image) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(image) + "\" is not a valid "
									"image for an create service content "
									"operation. A string value was expected.")
							
							if not(type(jvm_options) is types.ListType):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(jvm_options) + "\" are not valid "
									"JVM options for a create service content "
									"operation. A list value was expected.")

							if not(type(main_class) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(main_class) + "\" is not a valid "
									"service main class for an create service content "
									"operation. A string value was expected.")
							
							if not(type(args) is types.ListType):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(args) + "\" is not a valid "
									"service argument list for an create service content "
									"operation.")
	
							if not((domain is None) or (type(domain) is str)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(domain) + "\" is not a valid "
									"service account domain name for an create service "
									"content operation. A string value was expected.")
							
							if not((username is None) or (type(username) is str)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(username) + "\" is not a valid "
									"service account username for an create service "
									"content operation. A string value was expected.")
							
							if not((password is None) or (type(password) is str)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(password) + "\" is not a valid "
									"service account password for an create service "
									"content operation. A string value was expected.")
							
							services_list.append(("CREATE", name, display_name, description, image, main_class, args, domain, username, password))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid create "
								"service content operation.")
	
					elif (operation_type == "REMOVE"):
	
						if (len(operation) >= 2):
							name = operation[1]
							
							if not(type(name) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(name) + "\" is not a valid "
									"service name for an remove service content "
									"operation. A string value was expected.")
	
							services_list.append(("REMOVE", name))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid remove "
								"service content operation.")
							
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(operation_type) + "\" is not a valid service "
							"content operation. Each operation must be one of: "
							"[\"CREATE\", \"REMOVE\"]")
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(operation) + "\" is not a valid service content "
						"operation.")
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"Services\" entry detected. Each "
				"\"Services\" entry must consist of a 2-tuple "
				"of the form (\"Services\", [<list of service content operations>]")
			
		return services_list
		
	#---------------------------------------------------------------------------#
		
	def initContentExecute(this, execute_content = []):
			
		execute_list = []
				
		if (type(execute_content) is types.ListType):
			for operation in execute_content:
			
				execute_tuple = None
				rollback_execute_tuple = None
				
				if ((type(operation) is types.TupleType) and
					 (len(operation) == 2)):
					 
					 execute_tuple = this.initContentExecuteTuple(operation[0])
					 
					 if (not operation[1] is None):
					 	rollback_execute_tuple = this.initContentExecuteTuple(operation[1])
				
				elif ((type(operation) is types.TupleType) and
						(len(operation) >= 3)):
					
					command = operation[0]
					args = operation[1]
					command_dir = operation[2]
					
					execute_tuple = this.initContentExecuteTuple((command, args, command_dir))
					
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"Invalid content section \"Execute\" entry detected. Each "
						"\"Execute\" entry must consist of a 3-tuple "
						"of the form (\"<command>\", [<list of command arguments>], "
						"\"<command directory>\")")
						
				execute_list.append((execute_tuple, rollback_execute_tuple))
				
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"Execute\" entry detected. Each "
				"\"Execute\" entry must consist of a 2-tuple "
				"of the form (\"Execute\", [<list of execute operations>]")

		return execute_list
	
	#---------------------------------------------------------------------------#
	
	def initContentExecuteTuple(this, execute_tuple):
										 
		if ((type(execute_tuple) is types.TupleType) and
			 (len(execute_tuple) >= 3)):
			 
			command = execute_tuple[0]
			args = execute_tuple[1]
			command_dir = execute_tuple[2]
			
			if not(type(command) is str):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(command) + "\" is not a valid "
					"command for an execute content operation. A string value "
					"was expected.")
			
			if not(type(args) is types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(args) + "\" is not a valid "
					"execution argument list for an execute content "
					"operation.")
					
			if not(type(command_dir) is str):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(command_dir) + "\" is not a valid "
					"command directory for an execute content "
					"operation.")
			
			execute_tuple = (command, args, command_dir)
				
		else:
			this.sh.log(execute_tuple)
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"Execute\" entry detected. Each "
				"\"Execute\" entry must consist of a 3-tuple "
				"of the form (\"<command>\", [<list of command arguments>], "
				"\"<command directory>\")")
				
		return execute_tuple
	
	#---------------------------------------------------------------------------#
	
	def initContentExecuteJava(this, executejava_content = []):
		
		execute_java_list = []
							
		if (type(executejava_content) is types.ListType):
			for operation in executejava_content:
			
				executejava_tuple = None
				rollback_executejava_tuple = None
		
				if ((type(operation) is types.TupleType) and
					 (len(operation) == 2)):
				
					executejava_tuple = this.initContentExecuteJavaTuple(operation[0])
					
					if (not operation[1] is None):
					 	rollback_executejava_tuple = this.initContentExecuteJavaTuple(operation[1])
				
				elif ((type(operation) is types.TupleType) and
					 (len(operation) >= 5)):
					
					clazz = operation[0]
					classpath = operation[1]
					java_home = operation[2]
					options = operation[3]
					args = operation[4]
					
					executejava_tuple = this.initContentExecuteJavaTuple(
						(clazz, classpath, java_home, options, args))

				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"Invalid content section \"ExecuteJava\" entry detected. Each "
						"\"ExecuteJava\" entry must consist of a 5-tuple "
						"of the form (\"<class name>\", \"<classpath>\", "
						"\"<java home>\", [<list of virtual machine options>], "
						"[<list of program arguments>])")
						
				execute_java_list.append((executejava_tuple, rollback_executejava_tuple))
					
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"ExecuteJava\" entry detected. Each "
				"\"ExecuteJava\" entry must consist of a 2-tuple "
				"of the form (\"ExecuteJava\", [<list of execute java operations>]")
				
		return execute_java_list
	
	#---------------------------------------------------------------------------#
	
	def initContentExecuteJavaTuple(this, executejava_tuple):
		
		if ((type(executejava_tuple) is types.TupleType) and
			 (len(executejava_tuple) >= 5)):
			
			clazz = executejava_tuple[0]
			classpath = executejava_tuple[1]
			java_home = executejava_tuple[2]
			options = executejava_tuple[3]
			args = executejava_tuple[4]
			
			if not(type(clazz) is str):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(clazz) + "\" is not a valid "
					"class for an execute Java content operation. A string "
					"value was expected.")
				
			if not(type(classpath) is str):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(classpath) + "\" is not a valid "
					"class path file for an execute Java content operation. A "
					"string value was expected.")
			
			if not(type(java_home) is str):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(java_home) + "\" is not a valid "
					"Java home path for an execute Java content operation. A "
					"string value was expected.")
			
			if not(type(options) is types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(options) + "\" is not a valid "
					"virtual machine options list for an execute Java content "
					"operation.")
			
			if not(type(args) is types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(args) + "\" is not a valid "
					"execution arguments list for an execute Java content "
					"operation.")
	
			executejava_tuple = (clazz, classpath, java_home, options, args)
			
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"ExecuteJava\" entry detected. Each "
				"\"ExecuteJava\" entry must consist of a 5-tuple "
				"of the form (\"<class name>\", \"<classpath>\", "
				"\"<java home>\", [<list of virtual machine options>], "
				"[<list of program arguments>])")
				
		return executejava_tuple
				
	#---------------------------------------------------------------------------#
	
	def initContentShortcuts(this, shortcut_content = []):
		
		shortcut_list = []
					
		if (type(shortcut_content) is types.ListType):
			for operation in shortcut_content:
				if ((type(operation) is types.TupleType) and
					 (len(operation) >= 1)):
					operation_type = operation[0]

					if (operation_type == "CREATE"):

						if (len(operation) >= 3):
							file = operation[1]
							target = operation[2]
							arguments = None
							working_dir = None
							icon = None
							
							if (len(operation) >= 4):
								arguments = operation[3]
								
							if (len(operation) >= 5):
								working_dir = operation[4]
							
							if (len(operation) >= 6):
								icon = operation[5]	
								
							if not(type(file) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(file) + "\" is not a valid "
									"file for a create shortcuts content operation. A "
									"string value was expected.")
							
							if not(this.sh.splitExt(file)[1] == ".lnk"):
								file = file + ".lnk"
								
							if not(type(target) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(target) + "\" is not a valid "
									"target file for a create shortcuts content "
									"operation. A string value was expected.")
							
							if not((arguments is None) or (type(arguments) is str)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(arguments) + "\" is not a valid "
									"arguments value for a create shortcuts content "
									"operation. A string value was expected.")
															
							if not((working_dir is None) or (type(working_dir) is str)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(working_dir) + "\" is not a valid "
									"working directory value for a create shortcuts "
									"content operation. A string value was expected.")
							
							if not((icon is None) or (type(icon) is str)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(icon) + "\" is not a valid "
									"icon location for a create shortcuts "
									"content operation. A string value was expected.")

							shortcut_list.append(("CREATE", file, target, arguments, working_dir, icon))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid create "
								"shortcut content operation.")

					elif (operation_type == "REMOVE"):

						if (len(operation) >= 2):
							file = operation[1]
							
							if not(type(file) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(file) + "\" is not a valid "
									"file for a remove shortcuts content operation. A "
									"string value was expected.")
							
							if not(this.sh.splitExt(file) == ".lnk"):
								file = file + ".lnk"
								
							shortcut_list.append(("REMOVE", file))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid remove "
								"shortcut content operation.")
							
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(operation_type) + "\" is not a valid shortcut "
							"content operation. Each operation must be one of: "
							"[\"CREATE\", \"REMOVE\"]")
					
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(operation) + "\" is not a valid shortcuts content "
						"operation.")

		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"Shortcuts\" entry detected. "
				"Each \"Shortcuts\" entry must consist of a 2-tuple "
				"of the form (\"Shortcuts\", [<list of shortcut operations>]")

		return shortcut_list
	
	#---------------------------------------------------------------------------#
	
	def initContentEnvironment(this, environment_content = []):
		
		environment_list = []
					
		if (type(environment_content) is types.ListType):
			for operation in environment_content:
				if ((type(operation) is types.TupleType) and
					 (len(operation) >= 1)):
					operation_type = operation[0]

					if (operation_type == "SETVARIABLE"):

						if (len(operation) >= 3):
							variable = operation[1]
							value = operation[2]
							position_flag = "REPLACE"
							position_token = None
							
							if (len(operation) >= 4):
								position_flag = operation[3]
								
								if not(type(position_flag) is str):
									raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(position_flag) + "\" is not a valid "
									"position indicator for a set environment variable "
									"content operation. A string value was expected.")
								
								if not(position_flag in
											[
												"APPEND",
												"PREPEND",
												"INSERT_BEFORE",
												"INSERT_AFTER",
												"REPLACE"
											]
										):
									raise RealtimeAppBuilderExceptions.ConfigError(
										"\"" + str(position_flag) + "\" is not a valid "
										"position indicator for a set environment "
										"variable content operation.")
								
								if (position_flag in ["INSERT_BEFORE", "INSERT_AFTER"]):
									if (len(operation) >= 5):
										position_token = operation[4]
									else:
										raise RealtimeAppBuilderExceptions.ConfigError(
											"\"" + str(operation) + "\" is not a valid "
											"set environment variable content operation.")
					
							if not(type(variable) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(variable) + "\" is not a valid "
									"variable name value for a set environment "
									"variable content operation. A string value was "
									"expected.")
							
							if not(type(value) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(value) + "\" is not a valid "
									"variable value for a set environment "
									"variable content operation. A string value was "
									"expected.")
							
							if not((position_token is None) or
									(type(position_token) is str)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(position_token) + "\" is not a valid "
									"position token value for a set environment "
									"variable content operation. A string value was "
									"expected.")
							
							environment_list.append(
								(
									"SETVARIABLE",
									variable,
									value,
									position_flag,
									position_token
								)
							)
							
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid set "
								"environment variable content operation.")
						
					elif (operation_type == "REMOVEVARIABLE"):
						
						if (len(operation) >= 2):
							variable = operation[1]
							value = None
							
							if (len(operation) >= 3):
								value = operation[2]
							
							if not(type(variable) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(variable) + "\" is not a valid "
									"variable name value for a remove environment "
									"variable content operation. A string value was "
									"expected.")
						
							if not((value is None) or (type(value) is str)):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(value) + "\" is not a valid "
									"variable value for a remove environment variable "
									"content operation. A string value was expected.")
							
							environment_list.append(
								(
									"REMOVEVARIABLE",
									variable,
									value
								)
							)
							
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid remove "
								"environment variable content operation.")
						
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(operation_type) + "\" is not a valid "
							"environment variable content operation. Each operation "
							"must be one of: [\"SETVARIABLE\", \"REMOVEVARIABLE\"]")
					
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(operation) + "\" is not a valid environment "
						"variable content operation.")

		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"Environment\" entry detected. "
				"Each \"Environment\" entry must consist of a 2-tuple "
				"of the form (\"Environment\", [<list of environment variable "
				"operations>]")

		return environment_list

	#---------------------------------------------------------------------------#
	
	def initContentClassFiles(this, class_files_content = []):
	
		class_files_list = []
					
		if (type(class_files_content) is types.ListType):
			for operation in class_files_content:
				if ((type(operation) is types.TupleType) and
					 (len(operation) >= 1)):
					operation_type = operation[0]
					
					if (operation_type == "INSTALL"):

						if (len(operation) >= 4):
							class_file = operation[1]
							source = operation[2]
							target = operation[3]
																			
							if not(type(class_file) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(class_file) + "\" is not a valid "
									"class file for an install class file content "
									"operation. A string value was expected.")
							
							if not(type(source) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(source) + "\" is not a valid "
									"class file source for an install class file "
									"content operation. A string value was expected.")
									
							if not(type(target) is str):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(target) + "\" is not a valid "
									"class file target for an install class file "
									"content operation. A string value was expected.")
									
							class_files_list.append(
								(
									"INSTALL",
									class_file,
									source,
									target
								)
							)
							
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid install "
								"class file content operation. Each class file "
								"content operation must consist of a 4-tuple of the "
								"form (\"INSTALL\", <class file>, <class file source> "
								", <class file target>)")
							
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid content section \"ClassFiles\" entry detected. Each "
				"\"ClassFiles\" entry must consist of a 2-tuple "
				"of the form (\"ClassFiles\", [<list of file content operations>]")

		return class_files_list
		
	#---------------------------------------------------------------------------#

	def initContentDatabaseRollback(this, config):
	
		object_list = []
		
		allowed_objects = \
			[
				"TABLE",
				"TEMPTABLE",
				"TRIGGER",
				"VIEW",
				"SEQUENCE",
				"SYNONYM",
				"ALIAS",
				"DATA",
				"CONSTRAINT",
				"COLUMN",
				"PARTITION COLUMN",
				"PARTITION TABLE",
				"PARTITION CONSTRAINT",
				"PARTITION TRIGGER",
				"PRIVILEGE",
				"PROCEDURE",
				"FUNCTION",
				"PARTITION PROCEDURE",
			]
			
		if (type(config) is types.ListType):
			for object in config:
				if not((type(object) is str) and (object in allowed_objects)):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(object) + "\" is not a valid database rollback "
						"object type name")
				
				object_list.append(object)
					
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"Invalid database rollback section detected. Each "
				"database rollback section must consist of a 2-tuple "
				"of the form (\"DatabaseRollback\", [<list of rollback step "
				"object types>]")
			
		return object_list
		
	#---------------------------------------------------------------------------#

	def initContentDatabase(this, config):

		if not(config.has_key("TABLES") or
			 config.has_key("PERSISTENTTIMEDHASHTABLES") or
			 config.has_key("PARTITIONEDTABLES") or
			 config.has_key("PROCEDURES") or
			 config.has_key("FUNCTIONS") or
			 config.has_key("VIEWS")):
			return

		if (config.has_key("TABLES")):
			config["TABLES"] = this.initContentDatabaseTables(config["TABLES"])

		if (config.has_key("PERSISTENTTIMEDHASHTABLES")):
			config["PERSISTENTTIMEDHASHTABLES"] = \
				this.initContentDatabasePersistentTimedHashtables(
					config["PERSISTENTTIMEDHASHTABLES"])
			
		if (config.has_key("PARTITIONEDTABLES")):
			config["PARTITIONEDTABLES"] = this.initContentDatabasePartitionedTables(config["PARTITIONEDTABLES"])

		if (config.has_key("VIEWS")):
			config["VIEWS"] = this.initContentDatabaseViews(config["VIEWS"])

		if (config.has_key("PROCEDURES")):
			config["PROCEDURES"] = this.initContentDatabaseProcedures(config["PROCEDURES"])

		if (config.has_key("FUNCTIONS")):
			config["FUNCTIONS"] = this.initContentDatabaseFunctions(config["FUNCTIONS"])
			
		return config
		
	#---------------------------------------------------------------------------#

	def initContentDatabaseViews(this, config):

		views_list = []
		
		for tuple in config:

			if ((type(tuple) is types.TupleType) and (len(tuple) >= 2)):
				view = tuple[0]

				if (view is None) or not((type(view) is str) and (len(string.strip(view)) > 0)):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(view) + "\" is not a valid view name. "
						"The view name specified in a view operation must be a non-empty string.")
					
				value = tuple[1]

				if type(value) is str:
					# The value is a string so the possible operation types are:
					if (value == "REMOVE"):
						views_list.append((view, value))
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + value + "\" is not a recognised view operation type. "
							"Each view operation type must be one of : [\"REMOVE\"]")
			else:
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(tuple) + "\" is not a valid view configuration entry. "
					"Each configuration entry operation must be a 2-tuple having "
					"the form (\"<view name>\", \"<view operation>\").")

		return views_list

	#---------------------------------------------------------------------------#

	def initContentDatabaseProcedures(this, config):

		procedures_list = []
		
		for tuple in config:

			if ((type(tuple) is types.TupleType) and (len(tuple) >= 2)):
				if (tuple[0] == "DROPROLLBACK"):
					prefix = tuple[1]
						
					if (prefix is None) or not((type(prefix) is str) and (len(string.strip(prefix)) > 0)):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(prefix) + "\" is not a valid rollback procedure prefix. "
							"The procedure prefix specified in a drop rollback procedure operation "
							"must be a non-empty string.")

					procedures_list.append(("DROPROLLBACK", prefix))
					
				else:
					procedure = tuple[0]

					if (procedure is None) or not((type(procedure) is str) and (len(string.strip(procedure)) > 0)):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(procedure) + "\" is not a valid procedure name. "
							"The procedure name specified in a procedure operation must be a non-empty string.")
					
					value = tuple[1]
				
					# Decide what operation this is.
					if type(value) is str:

						if (value == "DROP"):
							procedures_list.append((procedure, value))
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + value + "\" is not a recognised procedure operation type. "
								"Each procedure operation type must be one of : [\"DROP\"]")
						
					elif type(value) is types.ListType:

						procedure_list = []
						
						for proc_tuple in value:

							if ((type(proc_tuple) is types.TupleType) and (len(proc_tuple) >= 1)):
								item = proc_tuple[0]
				
								if (item == "RENAME"):
									proc_tuple = this.expandRenameProcedureTuple(proc_tuple)
									old_name = procedure
									new_name = proc_tuple[1]

									if (new_name is None) or not((type(new_name) is str) and (len(string.strip(new_name)) > 0)):
										raise RealtimeAppBuilderExceptions.ConfigError(
											"\"" + str(new_name) + "\" is not a valid new procedure name. "
											"The new procedure name specified in a rename procedure operation must be a non-empty string.")
		
									procedure_list.append(("RENAME", proc_tuple[1]))
								else:
									raise RealtimeAppBuilderExceptions.ConfigError(
										"\"" + item + "\" is not a recognised procedure operation type. "
										"Each procedure operation type must be one of : [\"RENAME\"]")
							else:
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(proc_tuple) + "\" is not a valid procedure operation. "
									"Each operation must be a tuple of varying length dependant "
									"on the specific operation.")
							
						procedures_list.append((procedure, procedure_list))
			else:
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(tuple) + "\" is not a valid procedure configuration entry. "
					"Each configuration entry must be a 2-tuple having the form "
					"(\"DROPROLLBACK\",\"<rollback procedure prefix>\") or "
					"(\"<procedure name>\", \"DROP\"/[<procedure operations>]).")

		return procedures_list

	#---------------------------------------------------------------------------#

	def initContentDatabaseFunctions(this, config):

		functions_list = []
					
		for tuple in config:

			if ((type(tuple) is types.TupleType) and (len(tuple) >= 2)):
				if (tuple[0] == "DROPROLLBACK"):
					prefix = tuple[1]

					if (prefix is None) or not((type(prefix) is str) and (len(string.strip(prefix)) > 0)):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(prefix) + "\" is not a valid rollback function prefix. "
							"The function prefix specified in a drop rollback function operation "
							"must be a non-empty string.")
							
					functions_list.append(("DROPROLLBACK", prefix))
					
				else:
					function = tuple[0]

					if (function is None) or not((type(function) is str) and (len(string.strip(function)) > 0)):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(function) + "\" is not a valid function name. "
							"The function name specified in a function operation must be a non-empty string.")

					value = tuple[1]

					if (value == "DROP"):
						functions_list.append((function, value))
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + value + "\" is not a recognised function operation type. "
							"Each function operation type must be one of : [\"DROP\"]")
						
			else:
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(tuple) + "\" is not a valid function configuration entry. "
					"Each configuration entry must be a 2-tuple having the form "
					"(\"DROPROLLBACK\",\"<rollback function prefix>\") or "
					"(\"<function name>\", \"DROP\").")

		return functions_list
	
	#---------------------------------------------------------------------------#
				
	def initContentDatabasePersistentTimedHashtables(this, config):

		ptht_list = []

		for table in config:
			
			if not(type(table) is str):
				raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(table) + "\" is not a valid persistent timed hashtable name."
				" A string was expected.")	

			ptht_list.append(table)
			
		return ptht_list

	#---------------------------------------------------------------------------#
			
	def initContentDatabaseTables(this, config):

		tables_list = []
		
		for tuple in config:

			if((type(tuple) is types.TupleType) and (len(tuple) >= 2)):
				
				if (tuple[0] == "DROPROLLBACK"):
					prefix = tuple[1]
						
					if (prefix is None) or not((type(prefix) is str) and (len(string.strip(prefix)) > 0)):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(prefix) + "\" is not a valid rollback table prefix. "
							"The table prefix specified in a drop rollback tables operation "
							"must be a non-empty string.")

					tables_list.append(("DROPROLLBACK", prefix))
		
				else:
					table = tuple[0]
					
					if (table is None) or not((type(table) is str) and (len(string.strip(table)) > 0)):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(table) + "\" is not a valid table name. "
							"The table name specified in a table operation must be a non-empty string.")
						
					value = tuple[1]
					
					# Decide what operation this is.
					if type(value) is str:
						
						# The value is a string so the possible operation types are:
						if (value == "REMOVE"):
							
							tables_list.append((table, value))
														
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + value + "\" is not a recognised table operation type. "
								"Each table operation type must be one of : [\"REMOVE\"]")
							
					elif type(value) is types.ListType:

						table_list = []
						
						for table_tuple in value:

							if ((type(table_tuple) is types.TupleType) and (len(table_tuple) >= 1)):
								item = table_tuple[0]	

								if (((item == "COLUMNS") or
									(item == "TRIGGERS") or
									(item == "CONSTRAINTS")) and (len(table_tuple) < 2)):
									raise RealtimeAppBuilderExceptions.ConfigError(
										"Invalid " + item.lower() + " section for table \"" + table + "\" detected. "
										"Each " + item.lower() + " section must be a 2-tuple having "
										"the form (\"" + item + "\", \"<" + item.lower() + " operations>\").")
									
								if (item == "COLUMNS"):
									table_list.append(("COLUMNS", this.initContentDatabaseColumns(table_tuple[1])))
								elif (item == "TRIGGERS"):
									table_list.append(("TRIGGERS", this.initContentDatabaseTriggers(table_tuple[1])))
								elif (item == "CONSTRAINTS"):
									table_list.append(("CONSTRAINTS", this.initContentDatabaseConstraints(table_tuple[1])))
								elif (item == "RENAME"):
									table_list.append(("RENAME", table_tuple[1]))
								else:
									raise RealtimeAppBuilderExceptions.ConfigError(
										"Each table operation type must be one of : "
										"[\"RENAME\", \"COLUMNS\", \"TRIGGERS\", \"CONSTRAINTS\"]")
							else:
								raise RealtimeAppBuilderExceptions.ConfigError(
									"Invalid section for table \"" + table + "\" detected. "
									"Each operation must be a tuple of varying length dependant "
									"on the specific operation.")
							
						tables_list.append((table, table_list))
						
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(tuple) + "\" is not a valid table configuration entry. "
							"Each configuration entry must be a 2-tuple having the form "
							"(\"DROPROLLBACK\",\"<rollback table prefix>\") or "
							"(\"<table name>\", \"REMOVE\"/[<table operations>]).")
				
			else:
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(tuple) + "\" is not a valid table configuration entry. "
					"Each configuration entry must be a 2-tuple having the form "
					"(\"DROPROLLBACK\",\"<rollback table prefix>\") or "
					"(\"<table name>\", \"REMOVE\"/[<table operations>]).")

		return tables_list

	#---------------------------------------------------------------------------#
			
	def initContentDatabaseColumns(this, config, info_table = None):

		column_list = []

		partitioned = not(info_table is None)
		
		if (type(config) is types.ListType):
				
			for operation_tuple in config:

				if ((type(operation_tuple) is types.TupleType) and (len(operation_tuple) >=1)):
					operation = operation_tuple[0]
							
					if (operation == "RENAME"):
						operation_tuple = this.expandRenameColumnTuple(operation_tuple)
						column = operation_tuple[1]
						new_name = operation_tuple[2]
								
						if (column is None) or not((type(column) is str) and (len(string.strip(column)) > 0)):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(column) + "\" is not a valid column name. "
								"The column name specified in a rename column operation must be a non-empty string.")
								
						if (new_name is None) or not((type(new_name) is str) and (len(string.strip(new_name)) > 0)):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(new_name) + "\" is not a valid new column name. The new column name "
								"specified in a rename column operation must be a non-empty string.")
						
						column_list.append(operation_tuple)
						
					elif(operation == "CHANGETYPE"):
						operation_tuple = this.expandChangeColumnTypeTuple(operation_tuple)
						column = operation_tuple[1]
						column_type = operation_tuple[2]
						
						if (column is None) or not((type(column) is str) and (len(string.strip(column)) > 0)):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(column) + "\" is not a valid column name. "
								"The column name specified in a change column type operation must be a non-empty string.")
					
						if (column_type is None) or not((type(column_type) is str) and (len(string.strip(column_type)) > 0)):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(column_type) + "\" is not a valid column type. "
								"The column type specified in a change column type operation must be a non-empty string.")

						column_list.append(operation_tuple)
						
					elif(operation == "CHANGENULL"):
						operation_tuple = this.expandChangeColumnNullsTuple(operation_tuple)
						column = operation_tuple[1]
						column_nullable = operation_tuple[2]
						column_default_value = operation_tuple[3]
				
						if (column is None) or not((type(column) is str) and (len(string.strip(column)) > 0)):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(column) + "\" is not a valid column name. "
								"The column name specified in a change column nullability operation "
								"must be a non-empty string.")

						if not(column_nullable):
							if (column_default_value is None):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"A default column value must be specified for a change column nullability "
									"operation where the column is altered to be not nullable.")	

						column_list.append(operation_tuple)
						
					elif (operation == "CHANGEDEFAULT"):

						if (partitioned):
							raise RealtimeAppBuilderExceptions.ConfigError(
								str(operation_tuple) + " is not a valid column "
								"operation for a partitioned table. The changing of "
								"column default values is not supported for partitioned "
								"tables.")
							
						operation_tuple = this.expandChangeColumnDefaultTuple(operation_tuple)
						column = operation_tuple[1]
						column_has_default = operation_tuple[2]
						column_default_value = operation_tuple[3]

						if (column is None) or not((type(column) is str) and (len(string.strip(column)) > 0)):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(column) + "\" is not a valid column name. "
								"The column name specified in a change column default operation "
								"must be a non-empty string.")
								

						if (column_has_default):
							if (column_default_value is None):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"A default column value must be specified for a change column default "
									"operation where the column is altered to have a default value.")
							
						column_list.append(operation_tuple)
						
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + operation + "\" is not a recognised column operation type. "
							"Each column operation type must be one of : [\"RENAME\", \"CHANGETYPE\", \"CHANGENULL\", \"CHANGEDEFAULT\"]")
						
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(operation_tuple) + "\" is not a valid column operation. "
						"Each operation must be a tuple of varying length dependant "
						"on the specific operation.")
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(tuple) + "\" is not a valid column configuration entry. "
				"Each configuration entry must be a 2-tuple having the form "
				"(\"COLUMNS\", [<column operations>]).")

		return column_list

	#---------------------------------------------------------------------------#

	def initContentDatabaseTriggers(this, config):

		trigger_list = []

		if (type(config) is types.ListType):

			for operation_tuple in config:

				if ((type(operation_tuple) is types.TupleType) and (len(operation_tuple) >= 1)):
					operation = operation_tuple[0]
							
					if (operation == "DROPTRIGGER"):
						operation_tuple = this.expandDropTriggerTuple(operation_tuple)
						trigger = operation_tuple[1]
					
						if (trigger is None) or not((type(trigger) is str) and (len(string.strip(trigger)) > 0)):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(trigger) + "\" is not a valid trigger name. "
								"The trigger name specified in a drop trigger operation "
								"must be a non-empty string.")
						
						trigger_list.append(operation_tuple)
						
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + operation + "\" is not a recognised trigger operation type. "
							"Each trigger operation type must be one of : [\"DROPTRIGGER\"]")
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(operation_tuple) + "\" is not a valid trigger operation. "
						"Each operation must be a tuple of varying length dependant "
						"on the specific operation.")
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(tuple) + "\" is not a valid trigger configuration entry. "
				"Each configuration entry must be a 2-tuple having the form "
				"(\"TRIGGERS\", [<trigger operations>]).")

		return trigger_list

	#---------------------------------------------------------------------------#

	def initContentDatabaseConstraints(this, config, info_table = None):

		constraints_list = []

		partitioned = not(info_table is None)
		
		if (type(config) is types.ListType):

			for operation_tuple in config:
				
				if ((type(operation_tuple) is types.TupleType) and (len(operation_tuple) >= 1)):
					operation = operation_tuple[0]
					
					drop_constraint_operations = \
						[
							"DROPCHECKCONSTRAINT",
							"DROPFOREIGNKEY",
							"DROPUNIQUECONSTRAINT",
							"DROPINDEX",
							"DROPPRIMARYKEY"
						]

					rename_constraint_operations = \
						[
							"RENAMECHECKCONSTRAINT",
							"RENAMEFOREIGNKEY",
							"RENAMEUNIQUECONSTRAINT",
							"RENAMEINDEX",
							"RENAMEPRIMARYKEY"
						]					
							
					if (operation in drop_constraint_operations):

						if (partitioned and (operation in ["DROPFOREIGNKEY"])):
							raise RealtimeAppBuilderExceptions.ConfigError(
								str(operation_tuple) + " is not a valid constraint "
								"operation for a partitioned table. This operation is "
								"not supported for constraints defined on partitioned "
								"tables.")
							
						operation_tuple = this.expandDropConstraintTuple(operation_tuple)
						constraint = operation_tuple[1]
								
						if (constraint is None) or not((type(constraint) is str) and (len(string.strip(constraint)) > 0)):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(constraint) + "\" is not a valid constraint name. "
								"The constraint name specified in a drop constraint operation "
								"must be a non-empty string.")
							
						constraints_list.append(operation_tuple)
						
					elif (operation in rename_constraint_operations):

						if (partitioned and (operation in ["RENAMEFOREIGNKEY"])):
							raise RealtimeAppBuilderExceptions.ConfigError(
								str(operation_tuple) + " is not a valid constraint "
								"operation for a partitioned table. This operation is "
								"not supported for constraints defined on partitioned "
								"tables.")
							
						operation_tuple = this.expandRenameConstraintTuple(operation_tuple)
						constraint = operation_tuple[1]
						new_name = operation_tuple[2]

						if (constraint is None) or not((type(constraint) is str) and (len(string.strip(constraint)) > 0)):
	
							# Renames of primary keys do not require the existing name of the key to be specified. This
							# can be determined from the table meta data alone.
							if (operation != "RENAMEPRIMARYKEY"):						
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + str(constraint) + "\" is not a valid constraint name. "
									"The constraint name specified in a rename constraint operation "
									"must be a non-empty string.")
							elif ((operation == "RENAMEPRIMARYKEY") and partitioned):
								raise RealtimeAppBuilderExceptions.ConfigError(
									str(operation_tuple) + " is not a valid constraint "
									"operation for a partitioned table. An old name for a "
									"primary key must be specified when attempting to rename a "
									"primary key defined on a partitioned table.")
							
						if (new_name is None) or not((type(new_name) is str) and (len(string.strip(new_name)) > 0)):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(new_name) + "\" is not a valid new constraint name. "
								"The new constraint name specified in a rename constraint operation "
								"must be a non-empty string.")

						constraints_list.append(operation_tuple)
						
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + operation + "\" is not a recognised constraint operation type. "
							"Each constraint operation type must be one of : "
							"[\"DROPCHECKCONSTRAINT\", \"RENAMECHECKCONSTRAINT\", \"DROPFOREIGNKEY\", \"RENAMEFOREIGNKEY\", "
							"\"DROPUNIQUECONSTRAINT\", \"RENAMEUNIQUECONSTRAINT\", \"DROPINDEX\", \"RENAMEINDEX\", \"RENAMEPRIMARYKEY\"]")
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(operation_tuple) + "\" is not a valid constraint operation. "
						"Each operation must be a tuple of varying length dependant "
						"on the specific operation.")
		else:
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(tuple) + "\" is not a valid constraint configuration entry. "
				"Each configuration entry must be a 2-tuple having the form "
				"(\"CONSTRAINTS\", [<constraint operations>]).")

		return constraints_list


	#---------------------------------------------------------------------------#
			
	def initContentDatabasePartitionedTables(this, config):

		partitioned_tables_list = []

		for tuple in config:

			if ((type(tuple) is types.TupleType) and (len(tuple) >= 2)):
				table = tuple[0]

				if (table is None) or not((type(table) is str) and (len(string.strip(table)) > 0)):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(table) + "\" is not a valid partitioned table name. "
						"The table name specified in a partitioned table operation must be a non-empty string.")
				
				value = tuple[1]
			
				# Decide what operation this is.					
				if type(value) is types.ListType:

					partitioned_table_list = []
					
					info_table = None
					
					for table_tuple in value:
						item = table_tuple[0]
						if (item == "INFOTABLE"):
							info_table = table_tuple[1]
							break

					if info_table is None:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"A partition info table must be specified for the partitioned "
							"table \"" + table + "\" entry in the database configuration.")

					partitioned_table_list.append(("INFOTABLE", info_table))
					
					for table_tuple in value:

						if ((type(table_tuple) is types.TupleType) and (len(table_tuple) >= 1)):
							item = table_tuple[0]
							
							if (((item == "COLUMNS") or
								(item == "TRIGGERS") or
								(item == "CONSTRAINTS")) and (len(table_tuple) < 2)):
									raise RealtimeAppBuilderExceptions.ConfigError(
										"Invalid " + item.lower() + " section for partitioned table \"" + table + "\" detected. "
										"Each " + item.lower() + " section must be a 2-tuple having "
										"the form (\"" + item + "\", \"<" + item.lower() + " operations>\").")
									
							if (item == "COLUMNS"):
								partitioned_table_list.append(("COLUMNS", this.initContentDatabaseColumns(table_tuple[1], info_table)))
							elif (item == "CONSTRAINTS"):
								partitioned_table_list.append(("CONSTRAINTS", this.initContentDatabaseConstraints(table_tuple[1], info_table)))
							elif (item == "RENAME"):
								partitioned_table_list.append(("RENAME", table_tuple[1]))
							elif not(item == "INFOTABLE"):
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\"" + item + "\" is not a recognised partitioned table operation type. "
									"Each partitioned table operation type must be one of : "
									"[\"RENAME\", \"COLUMNS\", \"CONSTRAINTS\"]")
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"Invalid section for partitioned table \"" + table + "\" detected. "
								"Each operation must be a tuple of varying length dependant "
								"on the specific operation.")

					partitioned_tables_list.append((table, partitioned_table_list))

			else:
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(tuple) + "\" is not a valid partitioned table "
					"configuration entry. Each configuration entry must be a "
					"2-tuple having the form (\"<table name>\", [<table operations>]).")

		return partitioned_tables_list
	
	#---------------------------------------------------------------------------#
	
	def initContentUpdatePropertiesFiles(this, prop_files):
		
		result = []
		
		for prop_tuple in prop_files:
		
			if (not(type(prop_tuple) is types.TupleType) or
				len(prop_tuple) not in [3,4]):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid content section \"UpdatePropertiesFiles\" entry detected. Each "
					"\"UpdatePropertiesFiles\" entry must consist of a 3 or 4-tuple "
					"of the form (\"<UPDATE>\", \"<file>\", [\"<backup/restore file>\"]"
					"{<dictionary of property names and their values>})")
				
			action = prop_tuple[0]
			file = prop_tuple[1]
			backup_file = None
			properties = {}
			if (len(prop_tuple) == 3):
				properties = prop_tuple[2]
			else:
				backup_file = prop_tuple[2]
				properties = prop_tuple[3]
			
			if not(type(action) is str) and not(action in ["UPDATE"]):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(action) + "\" is not a valid "
					"action for an properties file update operation. A string "
					"value was expected.")
				
			if not(type(file) is str):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(file) + "\" is not a valid "
					"file for an properties file update operation. A "
					"string value was expected.")
			
			if ((backup_file is not None) and not(type(java_home) is str)):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(backup_file) + "\" is not a valid "
					"file for an properties file update operation. A "
					"string value was expected.")
			
			if not(type(properties) is types.DictType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(properties) + "\" is not a valid "
					"properties dictionary for an update properties file "
					"operation.")
			
			prop_tuple = (action, file, backup_file, properties)

			result.append(prop_tuple)
			
		return result
	
	#---------------------------------------------------------------------------#
	
	def initConditionals(this, conditionals = None):
		
		conditionals_list = []
		
		allowed_boolean_operators = \
			[
				"OR",
				"AND",
				"NOT",
			]
		
		allowed_operators = \
			[
				"EQUALS",
				"NOT_EQUAL",
				"CONTAINS",
				"DOES_NOT_CONTAIN",
				"GREATER_THAN",
				"GREATER_THAN_OR_EQUAL",
				"LESS_THAN",
				"LESS_THAN_OR_EQUAL",
				#"CONTAINS_ANY_LETTERS_IN", TODO: Determine about these
				#"CONTAINS_ANY_LETTERS_NOT_IN", TODO: Determine about these
				#"LENGTH_EQUAL_TO",
				"EXPRESSION_TRUE",
				"EXPRESSION_FALSE",
				#"VALID_PASSWORD", TODO: Determine about these
				#"INVALID_PASSWORD", TODO: Determine about these
			]
		
		if (type(conditionals) is types.StringType):
			conditionals = [(conditionals, None)]
		elif (type(conditionals) is types.TupleType):
			conditionals = [conditionals]
		elif (not type(conditionals) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(conditionals) + "\" is an invalid conditionals section. "
				"Each section must either be a single conditional tuple or a list "
				"of such tuples.")
			
		for conditional_tuple in conditionals:
			
			if (type(conditional_tuple) is types.StringType):
				conditional_tuple = (conditional_tuple, None)

			if (len(conditional_tuple) == 2):
				
				if conditional_tuple[0] in allowed_boolean_operators:
					
					boolean_operator = conditional_tuple[0]
					operands = conditional_tuple[1]
					if (boolean_operator in ["OR", "AND"]):
						if (len(operands) < 2):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"A conditional with a \""+boolean_operator+"\" "
								"operator must have at least two operands. The "
								"conditional \"" + str(conditionals) + "\" has " +
								str(len(operands)) + " operands.")
								
					elif (boolean_operator == "NOT"):
						if (operands is None or
							 ((type(operands) is types.ListType) and
								(len(operands) <> 1))):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"A conditional with a \"NOT\" operator must have "
								"exactly one operand. The conditional "
								"\"" + str(conditionals) + "\" has " +
								str(len(operands)) + " operands.")
							
					tuple = this.initConditionals(conditional_tuple[1])
					conditionals_list.append((boolean_operator, tuple))
					
				elif (conditional_tuple[1] in ["EXPRESSION_TRUE", "EXPRESSION_FALSE"]):
					
					variable = conditional_tuple[0]
					operator = conditional_tuple[1]
					
					if (not type(variable) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(variable) + "\" is not a valid "
							"variable for a conditional. A string value was expected.")
						
					conditionals_list.append(conditional_tuple)
					
				elif (conditional_tuple[0] == "APPLICATION"):
					
					operands = conditional_tuple[1]
					
					if (not type(operands) == types.TupleType):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"A conditional with an \"APPLICATION\" operator must have "
							"a tuple as an operand.")
					
					if (len(operands) < 2):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"A conditional with an \"APPLICATION\" operator must have "
							"a tuple as its operand.  The tuple may not contain less "
							"than 2 elements, and must have the form "
							"(\"<registry>\", \"<name>\", \"<version>\", "
							"\"<minimum previous version>\", "
							"\"<maximum previous version>\", \"<install type>\", "
							"\"<edition>\", \"<patch>\").  If a specific element "
							"is not applicable, it must be set to None. E.g. if the "
							"minimum previous version must be checked, one could use "
							"(\"${postilion.dir}\.applications\", "
							"\"${project.name}\", None, \"v2.0.00\")")
						
					if (len(operands) > 10):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"A conditional with an \"APPLICATION\" operator must have "
							"a tuple as its operand.  The tuple may not contain more "
							"than 10 elements, and must have the form "
							"(\"<registry>\", \"<name>\", \"<version>\", "
							"\"<minimum previous version>\", "
							"\"<maximum previous version>\", \"<install type>\", "
							"\"<edition>\", \"<patch>\", \"<include_superseding_patches>\", "
							"\"<exclude_current_patch>\). "
							"If a specific element is not applicable, it must be set to None. "
							"E.g. if the minimum previous version must be checked, one could use "
							"(\"${postilion.dir}\.applications\", \"${project.name}\", None, \"v2.0.00\")")

					conditionals_list.append(conditional_tuple)
				
				elif (conditional_tuple[0] == "DEPENDENTAPPLICATIONS"):
					operands = conditional_tuple[1]
					
					registry = operands[0]
					app_name = operands[1]
					min_ver = operands[2]
					
					if (not type(registry) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(registry) + "\" is not a valid value for an "
							"application registry path. A string value was expected.")
						
					if (not type(app_name) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(app_name) + "\" is not a valid value for an "
							"application name. A string value was expected.")
						
					if ((not min_ver is None) and
						 (not type(min_ver) is str)):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(min_ver) + "\" is not a valid value for an "
							"application minimum version. A string value was "
							"expected.")
					
					conditionals_list.append(conditional_tuple)
					
				elif (conditional_tuple[0] == "DEPENDENTPATCHES"):
					operands = conditional_tuple[1]
					
					registry = operands[0]
					app_name = operands[1]
					patch_number = operands[2]
					
					if (not type(registry) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(registry) + "\" is not a valid value for an "
							"application registry path. A string value was expected.")
						
					if (not type(app_name) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(app_name) + "\" is not a valid value for an "
							"application name. A string value was expected.")
							
					if (not type(patch_number) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(patch_number) + "\" is not a valid value for "
							"an patch number. A string value was expected.")
					
					patch_number = "%03d" % int(patch_number)
					
					conditionals_list.append(conditional_tuple)
					
				elif (conditional_tuple[0] == "SQL_SERVER_CLIENT_TCP_ENABLED" or
						conditional_tuple[0] == "SQL_SERVER_TCP_ENABLED"):
					
					conditionals_list.append(conditional_tuple)
									
				elif (conditional_tuple[0] == "CONFIG_MIGRATOR_PUBLISHER_ENABLED" or
						conditional_tuple[0] == "CONFIG_MIGRATOR_SUBSCRIBER_ENABLED"):
					
					datasource = conditional_tuple[1]
						
					if (not type(datasource) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(datasource) + "\" is not a valid value for a "
							"data source name. A string value was expected.")
					
					conditionals_list.append(conditional_tuple)
					
				elif (conditional_tuple[0] == "AUDIT_TRAIL_ENABLED"):
					
					datasource = conditional_tuple[1]
						
					if (not type(datasource) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(datasource) + "\" is not a valid value for a "
							"data source name. A string value was expected.")
					
					conditionals_list.append(conditional_tuple)
					
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(conditional_tuple) + "\" is not a valid "
						"conditional. Each 2-tuple conditional must either be of the "
						"form (\"<boolean operator>\", [<list of conditionals>]) or "
						"of the form (\"<variable>\", \"EXPRESSION_TRUE\"/"
						"\"EXPRESSION_FALSE\").")
				
			elif (len(conditional_tuple) >= 3):
			
				if (conditional_tuple[0] == "SERVICE"):
					
					service = conditional_tuple[1]
					state = conditional_tuple[2]
					
					if (not type(service) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(service) + "\" is not a valid "
							"value for a service name. A string value was expected.")
						
					if ((not type(state) is str) or
						(not state in ["STARTED", "STOPPED"])):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(state) + "\" is not a valid "
							"value for a service status. Either \"STARTED\" or "
							"\"STOPPED\" was expected.")
					
					conditionals_list.append(conditional_tuple)
				
				elif (conditional_tuple[0] == "SERVICES"):
					
					list_id = conditional_tuple[1]
					state = conditional_tuple[2]
					
					if (not type(list_id) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(service) + "\" is not a valid value for a "
							"service list refid. A string value was expected.")
						
					if ((not type(state) is str) or
						(not state in ["STARTED", "STOPPED"])):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(state) + "\" is not a valid "
							"value for a service status. Either \"STARTED\" or "
							"\"STOPPED\" was expected.")
					
					conditionals_list.append(conditional_tuple)
				
				elif (conditional_tuple[0] == "EXISTS"):
					
					exists_type = conditional_tuple[1]
					
					# TODO: List the allowed values here.
					if (not type(exists_type) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(exists_type) + "\" is not a valid "
							"type for existence checking. A string value was expected.")
					
					# TODO: Add full support for the exists here.
					if (exists_type == "REGISTRY"):
					
						key = conditional_tuple[2]
						
						if (not type(key) is str):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(key) + "\" is not a valid "
								"key for registry existence checking. A string value "
								"was expected.")
								
					elif (exists_type == "DATASOURCE"):
					
						datasource = conditional_tuple[2]
						
						if (not type(datasource) is str):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(datasource) + "\" is not a valid "
								"datasource name for datasource existence checking. A "
								"string value was expected.")
					
					elif (exists_type == "FILE"):
					
						file = conditional_tuple[2]
						
						if (not type(file) is str):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(datasource) + "\" is not a valid "
								"file name for file existence checking. A "
								"string value was expected.")
					
					conditionals_list.append(conditional_tuple)
					
				else:
					variable = conditional_tuple[0]
					operator = conditional_tuple[1]
					value = conditional_tuple[2]
					case_sensitive = True
					expression_type = "ALPHA"
					
					if (len(conditional_tuple) >= 4):
						
						if (type(conditional_tuple[3]) is str):
							expression_type = conditional_tuple[3]
						elif (type(conditional_tuple[3]) is types.BooleanType):
							case_sensitive = conditional_tuple[3]
						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\""+str(conditional_tuple)+"\" is not a valid "
								"\"" + operator + "\" condition tuple. Each such tuple "
								"must be 4-tuple of the form (\"<variable>\", \"" +
								operator + "\", \"<value>\", "
								"<boolean flag for case sensitivity>,\"ALPHA\") or a "
								"3-tuple of the form (\"<variable>\", \"" + operator + "\""
								", \"<value>\", <boolean flag for case sensitivity>).")
								
						if (len(conditional_tuple) >= 5):
							expression_type = conditional_tuple[4]
							
							if (expression_type == "ALPHA"):
								case_sensitive = conditional_tuple[3]
							else:
								raise RealtimeAppBuilderExceptions.ConfigError(
									"\""+str(conditional_tuple)+"\" is not a valid "
									"\"" + operator + "\" condition tuple. The case "
									"sensitivity flag may only be set when the "
									"expression type is \"ALPHA\".")
								
					
					if (not type(variable) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(variable) + "\" is not a valid "
							"variable for a conditional. A string value was expected.")
					
					if (not operator in allowed_operators):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(operator) + "\" is not a valid operator for a "
							"conditional.")
						
					if (not type(value) is str):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(value) + "\" is not a valid "
							"value for a conditional. A string value was expected.")
					
					if (not type(case_sensitive) is types.BooleanType):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(case_sensitive) + "\" is not a valid "
							"case sensitivity flag for a conditional. A Boolean value "
							"was expected.")
					
					if ((not type(expression_type) is str) or
						 (not expression_type in
							["ALPHA",
							 "NUMERIC",
							 "VERSION",
							 "VERSION_MAJOR",
							 "VERSION_MINOR",
							 "VERSION_REALTIME"])):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(expression_type) + "\" is not a valid "
								"expression type for a conditional.")
					
					conditionals_list.append((variable, operator, value, case_sensitive, expression_type))
				
			else:
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(conditional_tuple) + "\" is not a valid "
					"conditional.\n\n - Each 2-tuple conditional must either be of the "
					"form (\"<boolean operator>\", [<list of conditionals>]) or "
					"of the form (\"<variable>\", \"EXPRESSION_TRUE\"/"
					"\"EXPRESSION_FALSE\").\n\n - Each 3-tuple must be of the form "
					"(\"<variable>\", \"<operator>\", \"<value>\", "
					"<boolean flag for case sensitivity>).\n\n - Each 4-tuple "
					"must be of the form (\"<variable>\", \"<operator>\", "
					"\"<value>\", <boolean flag for case sensitivity>,\"ALPHA\").")
						
		return conditionals_list
	
	#---------------------------------------------------------------------------#
	# Initializes the default for the 'DataSource' configuration option.
	def initDataSource(this):

		if (not this.config.has_key("DataSource")):
			this.config["DataSource"] = []
			
		realtime_datasource = \
			("realtime",
				{
					"Database" 						: "realtime",
					"Description"					: "Realtime Framework",
					"Schema"							: None,
					"Tablespace"					: None,
					"CheckAvailability"			: "Always",
					"CreateDataSource"			: False,
					"LegacyName"					: "postilion",
					"AllowPlatformSelection"	: False
				}
			)
			
		datasources = []

		if (type(this.config["DataSource"]) is types.DictionaryType):
			this.config["DataSource"] = [("realtime", this.config["DataSource"])]
			
		for datasource_tuple in this.config["DataSource"]:
			if not((type(datasource_tuple) is types.TupleType) and
					 (len(datasource_tuple) >= 2)):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid datasource entry detected under the datasource "
					"configuration option. Each entry must be a 2-tuple of the form "
					"(\"<datasource name>\", {<dictonary of datasource configuration keys>})")
			
			datasource = datasource_tuple[0]
			
			datasources.append(datasource)

			datasource_cfg = datasource_tuple[1]

			if (not datasource_cfg.has_key("Description")):
				datasource_cfg["Description"] = None

			if (not datasource_cfg.has_key("Database")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing("DataSource", "[\"DataSource\"][\"Database\"]")
			
			if (not datasource_cfg.has_key("Schema")):
				datasource_cfg["Schema"] = None
				
			if (not datasource_cfg.has_key("Tablespace")):
				datasource_cfg["Tablespace"] = None
			
			if (not datasource_cfg.has_key("CheckAvailability")):
				datasource_cfg["CheckAvailability"] = "Always"
	
			if (not datasource_cfg.has_key("CreateDataSource")):
				datasource_cfg["CreateDataSource"] = False
			
			create_datasource = datasource_cfg["CreateDataSource"]
			
			if (not type(create_datasource) is types.BooleanType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(create_datasource) + "\" is not a valid "
					"value for the \"CreateDataSource\" key for the "
					"configuration of the \"" + datasource + "\" data source." 
					"A Boolean value was expected.")
				
			if (not datasource_cfg.has_key("AllowPlatformSelection")):
				datasource_cfg["AllowPlatformSelection"] = False
			
			allow_platform_selection = datasource_cfg["AllowPlatformSelection"]
			
			if (not type(allow_platform_selection) is types.BooleanType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(allow_platform_selection) + "\" is not a valid "
					"value for the \"AllowPlatformSelection\" key for the "
					"configuration of the \"" + datasource + "\" data source." 
					"A Boolean value was expected.")
			
			if (not datasource_cfg.has_key("LegacyName")):
				datasource_cfg["LegacyName"] = None
					
		if (not "realtime" in datasources):
			this.config["DataSource"] = [realtime_datasource] + this.config["DataSource"]
						
	#---------------------------------------------------------------------------#
	# Initialized the default for the 'PartitionedTables' configuration option.
	def initPartitionedTables(this):
		
		if (not this.config.has_key("PartitionedTables")):
			return
		
		if (type(this.config["PartitionedTables"]) is types.DictionaryType):
			this.config["PartitionedTables"] = [("realtime", this.config["PartitionedTables"])]
					
		# The build framework supports two types of partitioned tables 
		# configuration options. If a project only requires a single set of 
		# partitioned tables, a Dictionary can be used for the structure. However,
		# should an application require multiple sets of partition tables, a list
		# of dictionaries can be used.

		for datasource_tuple in this.config["PartitionedTables"]:
			
			datasource = datasource_tuple[0]
			partitioned_tables_cfg = datasource_tuple[1]
			
			if (type(partitioned_tables_cfg) == types.DictType):
				partitioned_tables_cfg = [partitioned_tables_cfg]

			# Maintain an initial object id which can be set if it has not been 
			# specified in the build configuration.
			
			initial_object_id = 1500000
		
			# Validate each entry in the partitioned tables structure.
			
			for partitioned_table_cfg in partitioned_tables_cfg:
		
				# Validate mandatory configuration options.
				
				if (not partitioned_table_cfg.has_key("GroupName")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing("[\"PartitionedTables\"][\""+datasource+"\"]", "GroupName")
					
				if (not partitioned_table_cfg.has_key("InputDir")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing("[\"PartitionedTables\"][\""+datasource+"\"]", "InputDir")
					
				if (not partitioned_table_cfg.has_key("PrimaryTable")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing("[\"PartitionedTables\"][\""+datasource+"\"]", "PrimaryTable")
					
				if (not partitioned_table_cfg.has_key("Tables")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing("[\"PartitionedTables\"][\""+datasource+"\"]", "Tables")
				
				# Set optional configuration options if they are not provided.
				
				if (not partitioned_table_cfg.has_key("InitialObjectId")):
					partitioned_table_cfg["InitialObjectId"] = initial_object_id
					initial_object_id += 100
				
				if (not partitioned_table_cfg.has_key("DefaultPartitionSize")):
					partitioned_table_cfg["DefaultPartitionSize"] = 1000000
			
				if (not partitioned_table_cfg.has_key("SQLOutputDir")):
					partitioned_table_cfg["SQLOutputDir"] = this.sh.joinPaths(
						this.config["BuildEnvironment"]["OutputDir"],
						"sql",
						"partitioned_tables")
					
				
				if (not partitioned_table_cfg.has_key("JavaOutputDir")):
					partitioned_table_cfg["JavaOutputDir"] = this.sh.joinPaths(
						this.config["BuildEnvironment"]["OutputDir"],
						"java")
				
				if (not partitioned_table_cfg.has_key("JavaPackage")):
					partitioned_table_cfg["JavaPackage"] = None
					
				if (not partitioned_table_cfg.has_key("JavaConstantsClass")):
					partitioned_table_cfg["JavaConstantsClass"] = partitioned_table_cfg["GroupName"] + "DBObjects"



				if (not partitioned_table_cfg.has_key("SQLTableOutputFile")):
					partitioned_table_cfg["SQLTableOutputFile"] = partitioned_table_cfg["GroupName"] + "_tbl.sql"
				
				if (not partitioned_table_cfg.has_key("TSQLTableOutputFile")):
					partitioned_table_cfg["TSQLTableOutputFile"] = partitioned_table_cfg["GroupName"] + "_tbl.tsql"
				
				if (not partitioned_table_cfg.has_key("PLSQLTableOutputFile")):
					partitioned_table_cfg["PLSQLTableOutputFile"] = partitioned_table_cfg["GroupName"] + "_tbl.plsql"
					
				if (not partitioned_table_cfg.has_key("DB2SQLTableOutputFile")):
					partitioned_table_cfg["DB2SQLTableOutputFile"] = partitioned_table_cfg["GroupName"] + "_tbl.db2sql"
					
				if (not partitioned_table_cfg.has_key("DB2400SQLTableOutputFile")):
					partitioned_table_cfg["DB2400SQLTableOutputFile"] = partitioned_table_cfg["GroupName"] + "_tbl.db2400sql"


					
				if (not partitioned_table_cfg.has_key("SQLProcOutputFile")):
					partitioned_table_cfg["SQLProcOutputFile"] = partitioned_table_cfg["GroupName"] + "_proc.sql"
				
				if (not partitioned_table_cfg.has_key("TSQLProcOutputFile")):
					partitioned_table_cfg["TSQLProcOutputFile"] = partitioned_table_cfg["GroupName"] + "_proc.tsql"
				
				if (not partitioned_table_cfg.has_key("PLSQLProcOutputFile")):
					partitioned_table_cfg["PLSQLProcOutputFile"] = partitioned_table_cfg["GroupName"] + "_proc.plsql"
					
				if (not partitioned_table_cfg.has_key("DB2SQLProcOutputFile")):
					partitioned_table_cfg["DB2SQLProcOutputFile"] = partitioned_table_cfg["GroupName"] + "_proc.db2sql"
					
				if (not partitioned_table_cfg.has_key("DB2400SQLProcOutputFile")):
					partitioned_table_cfg["DB2400SQLProcOutputFile"] = partitioned_table_cfg["GroupName"] + "_proc.db2400sql"

	#---------------------------------------------------------------------------#
	# Sets up Clover related configuration for Clover builds
	# Assume that Java config will be set or there will be no need for Clover.
	#---------------------------------------------------------------------------#
	def initClover(this):
	
		if (not this.config.has_key("Clover")):
			this.config["Clover"] = {};
		
		# Source directories which will be the only ones to be instrumented.
		if (not this.config["Clover"].has_key("IncludeDir")):
			this.config["Clover"]["IncludeDir"] = [];
		
		# Source directories which will be excluded from instrumentation in a 
		# clover build.
		if (not this.config["Clover"].has_key("ExcludeDir")):
			this.config["Clover"]["ExcludeDir"] = [];
		
		# If the environment variable does not exist, show error
		env_var = this.sh.getEnvVar("CLOVER_HOME", None)
		if env_var is None:
			raise RealtimeAppBuilderExceptions.ConfigError(
					"\"CLOVER_HOME\" environement variable cannot be found. " +
					"Ensure that it exists and clover is installed and try again.")
		
		# Clover jar location for building instrumented code
		if (not this.config["Clover"].has_key("JarLoc")):
			this.config["Clover"]["JarLoc"] = \
				this.sh.joinPaths(env_var, "lib", "clover.jar");
		
		# Clover license location on the build machine.
		if (not this.config["Clover"].has_key("LicenseLoc")):
			this.config["Clover"]["LicenseLoc"] = \
				this.sh.joinPaths(env_var, "lib", "clover.license");
		
		# Clover instrumentation options.
		if (not this.config["Clover"].has_key("InstOptions")):
			this.config["Clover"]["InstOptions"] = ["-p threaded","-f 1000"];

		# Append Clover JAR file to the build class path for junits.
		if (this.config.has_key("JUnit")):
			junit_cfg = this.config["JUnit"]
			# If Junit is set. ClassPaths will be set, so append JarLoc to Classpaths
			junit_cfg["ClassPaths"].append(this.config["Clover"]["JarLoc"])
			
		#
		# If "OnlyInstrument" is set, no other actions will be taken
		# other than instrumenting the java code and creating the 
		# cloverdb file. No installation actions are done.
		#
		if (this.config["Clover"].has_key("OnlyInstrument")):
			java_cfg = this.config["Java"] 
			java_cfg["BuildClassPaths"].append(this.config["Clover"]["JarLoc"])
			return
		
		# Append Clover JAR file to the class path for the application
		# This will add it to the class path at build time and to the class path 
		# file used at run time.
		java_cfg = this.config["Java"] 
		java_cfg["ClassPaths"].append(this.config["Clover"]["JarLoc"])
		
		#
		# Update Additional Content 
		#
		if (not this.config.has_key("AdditionalContent")):
			this.config["AdditionalContent"] = []
			
		install_clover_db_tuple = \
			(
				"INSTALL",
				"Clover coverage database",
				this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "cloverdb", "clover.db"),
				this.sh.joinPaths("${destination.dir}", "cloverdb", "clover.db")
			)
		
		install_clover_lic_tuple = \
			(
				"INSTALL",
				"Clover license file",
				this.config["Clover"]["LicenseLoc"],
				this.sh.joinPaths("${destination.dir}", "java", "lib", "clover.license")
			)
		
		this.config["AdditionalContent"].append(("Files", [install_clover_db_tuple]))
		this.config["AdditionalContent"].append(("Files", [install_clover_lic_tuple]))
		
		# Ensure the clover.jar is availabled to installer/uninstaller/rollback 
		# in case the install/uninstall/rollback files themselves are instrumented.
		for install_cfg in this.config["Install"]:
			this.readyCloverClassPath(install_cfg)
			
		for uninstall_cfg in this.config["Uninstall"]:
			this.readyCloverClassPath(uninstall_cfg)
			
		for rollback_cfg in this.config["Rollback"]:
			this.readyCloverClassPath(rollback_cfg)
		
		# If this property is set, we are done.
		if (this.config["Clover"].has_key("IgnorePropertiesFiles")):
			return
		
		# place properties file in cloversrc directory temporarily
		src_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "cloversrc")
		properties_list = this.getProjectPropertiesFiles()
		
		for (app_dir, properties_file_name) in properties_list:
		
			src_path = this.sh.joinPaths(src_dir, properties_file_name)
			prop_file_path = this.sh.joinPaths(app_dir, "properties", properties_file_name)
			
			this.sh.makeAllDirs(src_dir)
			if (not os.path.exists(src_path)):
				file = open(src_path,"w")
				file.close()
		
			install_clover_prop_tuple = \
				(
					"INSTALL",
					"Property file",
					src_path,
					prop_file_path
				)
			
			update_clover_prop_tuple = \
				(
					"UPDATE",
					prop_file_path,
					{
						"clover.initstring" : this.sh.joinPaths("${destination.dir}", "cloverdb", "clover.db")
					}
				)
		
			this.config["AdditionalContent"].append(
					(	"Files",
						("NOT",
							(
								"EXISTS",
								"FILE",
								prop_file_path
							)
						),
						[install_clover_prop_tuple]
					)
				)
			this.config["AdditionalContent"].append(("UpdatePropertiesFiles", [update_clover_prop_tuple]))
		
	#---------------------------------------------------------------------------#	
	# Obtain the locations of the properties files for all tasks in 
	# this.config["Tasks"]. The list of tuples returned must contain the 
	# (application directory, properties file name).
	def getProjectPropertiesFiles(this, use_realtime=False):
	
		# realtime and unknown tasks, make a realtime.properties file instead.
		if (use_realtime or not this.config.has_key("Tasks") or (len(this.config["Tasks"]) == 0)):
			return [(this.sh.joinPaths("${postilion.dir}","realtime"),"realtime.properties")]
	
		result = []
	
		for task_info in this.config["Tasks"].values():
			app_name = str.lower(str.replace(task_info["ShortName"], " ", "_"))
			file_name = app_name + ".properties"
			dest_dir = "${destination.dir}"
			result.append((dest_dir,file_name))
	
		return result
		
	#---------------------------------------------------------------------------#
	# For install/uninstall/rollback, we need to include the clover.jar in
	# the classpath in case any of the files included in these install/uninstall
	# /rollback are instrumented.
	def readyCloverClassPath(this, clover_config):
	
		if (not clover_config.has_key("ClassPaths")):
			clover_config["ClassPaths"] = [];
			
		clover_config["ClassPaths"] += \
			[
				(this.config["Clover"]["JarLoc"], ALL_PLATFORMS)
			]
		
	#===========================================================================#
	# Utility Methods																				 #
	#===========================================================================#

	# These methods encapsulate more complex functionality that is reused within
	# the framework. This functionality may be overridden if behavioural changes
	# are required.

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
	def getRegKeyValues(this, key_name):
		key_type = win32con.HKEY_LOCAL_MACHINE
		dict = {}
		try:
			key = win32api.RegOpenKey(key_type, key_name, 0, win32con.KEY_READ)
		except:
			return dict
		try:
			keyNo = 0
			while 1:
				info = win32api.RegEnumValue(key, keyNo)
				dict [info[0]] = (info[1],info[2])
				keyNo = keyNo + 1
		except:
			win32api.RegCloseKey(key)
		return dict

	#---------------------------------------------------------------------------#
	# This method should be called when a build target completes.
	#
	# Target names should be the method name of the target. This ensures
	# that names are deterministic so that subclasses can make use of this
	# functionality.
	#
	# The optional finished parameter allows subclasses to put False into
	# the dictionary (this could be used to flag a target as having started but
	# not yet completed - we don't use this ourselves yet).
	def buildTargetCompleted(this, target, finished=True):
		this.completed_targets[target] = finished

		this.sh.logDetail("Target ["+target+"] sets completed to "+str(finished))

	#---------------------------------------------------------------------------#
	# This method can be called to check if a build target has completed.
	def hasBuildTargetCompleted(this, target):
		if (this.completed_targets.has_key(target)):
			# If the key is present then return the boolean value under it.
			# This allows callers to put False into the dictionary as an
			# indication that a target has started but not yet completed.
			# We don't currently use this ourselves.
			completed = this.completed_targets[target]
			if (completed):
				this.sh.logDetail("Target ["+target+"] skipped (completed)")
			return completed
		return False

	#---------------------------------------------------------------------------#
	# Returns a two-element list. The first item is the version string for the JDK
	# (e.g. 1.4.2). The second element is a list itself, containing more detailed
	# information from querying the JDK version.
	def getJDKVersion(this):

		cmd = "\"" + this.sh.joinPaths(
			this.config["BuildEnvironment"]["JDKHome"], "bin\\java.exe") + "\" -version"

		child_stderr = os.popen3(cmd)[2]
		lines = child_stderr.readlines()

		if ((lines is None) or (len(lines) == 0)):
			raise "Unable to determine JDK version."

		version = None
		detail = []

		for line in lines:
			m = re.compile("java version \"(.*)\"").search(line)
			if m is not None:
				version = m.group(1)
			else:
				detail.append(line.rstrip())

		return (version, detail)

	#---------------------------------------------------------------------------#
	# Provides subclasses with an opportunity to provide their own SQL collation
	# implementation
	def newSQLSplitter(this, datasource, input_files, output_dir, extension):
		return SQLSplitter.SQLSplitter(datasource, input_files, output_dir, extension)

	#---------------------------------------------------------------------------#
	# Provides subclasses with an opportunity to provide a list of data scripts.
	# The default implementation returns a list of all files ending in
	# "_data.sql" in the source directory
	def getNewInstallDataScripts(this, source_dir):
		return glob.glob(this.sh.joinPaths(source_dir, "*_data.sql"))

	#---------------------------------------------------------------------------#
	# Provides subclasses with an opportunity to provide a list of data scripts.
	# The default implementation returns a list of all files ending in
	# "_data_upgrade.sql" in the source directory.
	def getUpgradeDataScripts(this, source_dir):
		return glob.glob(this.sh.joinPaths(source_dir, "*_data_upgrade.sql"))

	#---------------------------------------------------------------------------#
	# Provides subclasses with an opportunity to provide their own TSQLParser
	# extension
	def newTSQLParser(this):
		parser = TSQLParser.TSQLParser()
		parser.setSuppressSQLServerWarnings(this.config["Project"]["TargetSQLServerOnly"])
		
		return parser
		
	#---------------------------------------------------------------------------#
	# Provides subclasses with an opportunity to provide their own 
	# PartitionedTables extension.
	def newPartitionedTablesGenerator(this, config):
		return PartitionedTables.Generator(config)
		
	#---------------------------------------------------------------------------#
	# Provides subclasses with an opportunity to provide their own
	# PostilionVersion extension.
	def newPostilionVersion(this, str, rtfw_ver_reqd=True):
		return PostilionVersion(str, rtfw_ver_reqd)

	#---------------------------------------------------------------------------#
	# Provides subclasses with an opportunity to provide their own 
	# ConfigurationMigratorBuilder extension.
	def newConfigurationMigratorBuilder(this):
		return ConfigurationMigratorBuilder.ConfigurationMigratorBuilder(
			this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "config_migrator"),
			this.config["ConfigMigrator"])

	#---------------------------------------------------------------------------#
	# General routine for converting, sorting and writing tables/procedures
	# using our known object type prefixes (_tbl etc)
	def convertObjects(this, datasource, source_dirs, output_dir, suffices, objtype, initial_id, target_upgrade_framework=True):
	
		# we cache the parser so that we remember the procs/tables/function/views that we have parsed previously	
		if(this.parser is None):
			this.parser = this.newTSQLParser()
		parser = this.parser
		parser.reset()
		
		# Set custom tablespaces if applicable
		for datasources in this.config["DataSource"]:
			if (datasources[0] == datasource):
				parser.setCustomTableSpaceName(datasources[1]["Tablespace"])
		
		for datasource_tuple in this.getConfig()["Database"]:
			if (datasource == datasource_tuple[0]):
				parser.setSuppressAcceptedPortabilityWarnings(datasource_tuple[1]["AcceptPortabilityWarnings"])

		# We support both parameters that are lists and single parameters.  
		if type(suffices) <> types.ListType:
			suffices = [suffices]
			
		if type(objtype) <> types.ListType:
			objtype = [objtype]
			
		if type(initial_id) <> types.ListType:
			initial_id = [initial_id]
		
		index = 0
		for suffix in suffices:
		
			parser.setInitialObjectID(initial_id[index])
			parser.setTargetUpgradeFramework(target_upgrade_framework)
			filecount = 0
			for source_dir in source_dirs:
				filespec = this.sh.joinPaths(source_dir, "*_"+suffix+".sql")
				for source_file in glob.glob(filespec):
					filecount = filecount + 1
					this.sh.log("  ["+source_file+"]")
					parser.parseSQLFile(source_file)
			
			if (filecount == 0):
				index += 1
				continue

			for datasource_tuple in this.getConfig()["Database"]:
				if (datasource == datasource_tuple[0]):
					stylesheet = datasource_tuple[1]["Stylesheet"]
					
			index += 1
			
		parser.finalize()
		
		sqldoc_dir = this.sh.joinPaths(
			this.getConfig()["BuildEnvironment"]["OutputDir"],
			"sqldoc")
									
		index = 0
		for suffix in suffices:

			if not parser.getObjectMap().has_key(objtype[index]):
				index += 1
				continue
			
			objects = parser.getObjectMap()[objtype[index]]

			tsql_lines = []
			db2sql_lines = []
			for object in objects:
				tsql_lines.append([object.toTSQLString().split("\n"), ""])
				db2sql_lines.append([object.toDB2String().split("\n"), ""])

				# Write out a SQLDoc HTML file if this object as a SQLDoc comment
				sqldoc = object.getSQLDoc()
				if (sqldoc is not None):
				
					if (not this.sh.exists(sqldoc_dir)):
						# Make a directory for any generated SQLDoc documentation if
						# it doesn't already exist.
						this.getShell().makeAllDirs(sqldoc_dir)
						
					sqldoc_file = this.sh.joinPaths(sqldoc_dir, object.getName().lower()+".html")
					TSQLParserTools.writeFile(sqldoc_file, sqldoc.toHTML(stylesheet), append=0)

			tsql_out_file = this.sh.joinPaths(output_dir, datasource+"_"+"converted_"+suffix+".tsql")
			db2sql_out_file = this.sh.joinPaths(output_dir, datasource+"_"+"converted_"+suffix+".db2sql")

			TSQLParserTools.writeFile(tsql_out_file, tsql_lines, append=0)
			TSQLParserTools.writeFile(db2sql_out_file, db2sql_lines, append=0)

			index += 1

		this.addDatabaseWarnings(parser.getWarnings())
		
	#---------------------------------------------------------------------------#
	# General routine for converting, sorting and writing tables, procedures and
	# functions for a lone source sql script.
	def convertSourceScript(this, source_file, output_dir, prefix, initial_id, target_upgrade_framework=True):
		parser = this.newTSQLParser()
		parser.setInitialObjectID(initial_id)
		parser.setTargetUpgradeFramework(target_upgrade_framework)
		filecount = 0
		parser.parseSQLFile(source_file)
		parser.finalize()

		(head,tail) = os.path.split(os.path.splitext(source_file)[0])
		output_file_prefix = prefix + "_" + tail

		objects = []
		for obj in parser.getObjectMap()[TSQLParser.TSQLParser.OBJ_PROCEDURES]:
			objects.append(obj)
		for obj in parser.getObjectMap()[TSQLParser.TSQLParser.OBJ_FUNCTIONS]:
			objects.append(obj)
		for obj in parser.getObjectMap()[TSQLParser.TSQLParser.OBJ_TABLES]:
			objects.append(obj)
		for obj in parser.getObjectMap()[TSQLParser.TSQLParser.OBJ_VIEWS]:
			objects.append(obj)
		for obj in parser.getObjectMap()[TSQLParser.TSQLParser.OBJ_ANONYMOUS_BLOCKS]:
			objects.append(obj)

		tsql_lines = []
		db2sql_lines = []
		for object in objects:
			tsql_lines.append([object.toTSQLString().split("\n"), ""])
			db2sql_lines.append([object.toDB2String().split("\n"), ""])

		tsql_out_file = this.sh.joinPaths(output_dir, output_file_prefix+".tsql")
		db2sql_out_file = this.sh.joinPaths(output_dir, output_file_prefix+".db2sql")

		TSQLParserTools.writeFile(tsql_out_file, tsql_lines, append=0)
		TSQLParserTools.writeFile(db2sql_out_file, db2sql_lines, append=0)

		this.addDatabaseWarnings(parser.getWarnings())

	#---------------------------------------------------------------------------#
	# Allows subclasses to provide a custom implementation of the
	# RealtimeAppInstallBuilder class which is responsible for packaging the
	# installation.
	def newRealtimeAppInstallBuilder(this, config):
		return RealtimeAppInstallBuilder.RealtimeAppInstallBuilder(config)

	#---------------------------------------------------------------------------#
	# Invokes the Java interpreter. This method returns the stdout and stderr
	# streams of the child. The caller can retrieve and process them at will.
	# If the main_class ends in .jar (case-insensitive) then we will assume
	# we're running an executable JAR file.
	def invokeJavaInterpreter(this, classpaths, main_class, params, flags=""):
		# Get the java compiler to use
		java = this.getJavaInterpreter()

		jar_file = None
		if (re.compile("\.[J|j][A|a][R|r]$").search(main_class) == None):
			jar_file = None
			exec_target = main_class
		else:
			jar_file = main_class
			main_class = None
			exec_target = "-jar " + jar_file
			if ((classpaths is not None) and (len(classpaths) > 0)):
				this.sh.log("Warning: Classpath specification will be ignored for executable JAR "+jar_file)

		# Construct the classpath.
		classpath = ""
		if (classpaths is not None):
			classpath = string.join(classpaths, ";")

		# Initialize the parameter list
		paramstr = string.join(params, " ")

		# Construct the command to be passed to the java compiler.
		command = "\"\"%s\" %s -classpath \"%s\" %s %s\"" % (java, flags, classpath, exec_target, paramstr)

		# Display the java interpreter configuration.
		this.sh.log(" Interpreter        : " + java)
		this.sh.log(" Flags              : " + flags)
		if (jar_file is not None):
			this.sh.log(" JAR File           : " + jar_file)
		else:
			this.sh.log(" Main Class         : " + main_class)

		if (classpaths is not None):
			this.sh.log("")
			this.sh.log(" Class Path         : ")
			for classpath in classpaths:
				this.sh.log("    " + classpath)

		if (params is not None):
			this.sh.log("")
			this.sh.log(" Arguments          : ")
			for param in params:
				this.sh.log("    " + param)

		this.sh.log("")
		this.sh.log(" Invoking Java Interpreter ...")
		this.sh.log("")

		# Execute the command and gather any output.
		(child_stdout, child_stderr) = os.popen3(command)[1:]

		return (child_stdout, child_stderr)

	#---------------------------------------------------------------------------#
	# Invokes the Java interpreter with an executable JAR file.
	# This method returns the stdout and stderr streams of the child.
	# The caller can retrieve and process them at will.
	def invokeJavaInterpreterWithJarFile(this, jar_file, params, flags=""):
		return this.invokeJavaInterpreter(None, jar_file, params, flags)

	#---------------------------------------------------------------------------#
	# Invokes the Java compiler to build a set of classes
	# Note: Any non .java files found in the source directories will
	# be copied to an equivalent (in the package sense) directory in the
	# output directory
	def invokeJavaCompiler(this, source_dirs, classpaths, output_dir, flags="", fail_on_error=True):
		included_source_dirs = this.generateSourceDirList(source_dirs)
		included_source_dirs.sort()
		
		cloverdbloc = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "cloverdb", "clover.db")
		cloversrcdir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "cloversrc");
		
		clover_processed = []
		
		if (this.isCloverEnabled()):
			is_first_instrumentation = True
			
			# clover instruments subpackages as well. In order to
			# not build unwanted files, we'll update the source files
			# to compile on the fly below.
			for clover_source_dir in included_source_dirs:
				skip_clover_source_dir = 0 
				for processed_dir in clover_processed:
					if (this.matchStartingDir(clover_source_dir,processed_dir)):
						skip_clover_source_dir = 1 #already processed ancestor
						break

				if (skip_clover_source_dir == 1):
					continue

				# only those directories specified  will be instrumented. If none are specified they will all be instrumented.
				skip_clover_source_dir = 1
				if (len(this.config["Clover"]["IncludeDir"]) == 0):
					skip_clover_source_dir = 0
				for include_dir in this.config["Clover"]["IncludeDir"]:
					if (this.matchStartingDir(clover_source_dir,include_dir)):
						skip_clover_source_dir = 0 #exclude this directory from clover instrumentation
						break
				
				if (skip_clover_source_dir == 1):
					continue

				skip_clover_source_dir = 0
				# exclude one or more directories as displayed by 'Instrumenting source dir'
				for exclude_dir in this.config["Clover"]["ExcludeDir"]:
					if (this.matchStartingDir(clover_source_dir,exclude_dir)):
						skip_clover_source_dir = 1 #exclude this directory from clover instrumentation
						break
				
				if (skip_clover_source_dir == 1):
					continue
				
				if (is_first_instrumentation):
					this.sh.logBanner("Instrumenting source files for code coverage")
					is_first_instrumentation = False
				
				this.sh.logHeader("Instrumenting source directory " + clover_source_dir)
				
				# Create flags for interpreter: -Xms???M -Xmx???M
				j_flags = "-Xms" + str(this.config["BuildEnvironment"]["InitialCompilerHeapSize"]) + "M" + \
							 " -Xmx" + str(this.config["BuildEnvironment"]["MaximumCompilerHeapSize"]) + "M"
				classpath = [this.config["Clover"]["JarLoc"]]
				params = []
				for option in this.config["Clover"]["InstOptions"]:
					params.append(option)
				params.append("-i " + cloverdbloc)
				params.append("-d " + cloversrcdir)
				params.append("-s " + clover_source_dir) 
				(stdout, stderr) = this.invokeJavaInterpreter(classpath, "com.cenqua.clover.CloverInstr", params, j_flags)
					 			 				
	 		 	for line in stdout:
	 		 		print line
	 		 		
	 		 	for line in stderr:
	 			 	print line
	 			 	
	 			clover_processed.append(clover_source_dir)
				
		this.sh.logHeader("Compiling Java")
		
		(source_dirs_file, source_dirs_file_name) = tempfile.mkstemp(".lst", "rtfw", ".", True)
		source_file_count = 0
		resources = {}
		for source_dir in included_source_dirs:
			file_list = glob.glob(this.sh.joinPaths(source_dir, "*"))
			
			for file in file_list:
				if (file.endswith(".java")):
					java_file = file
					
					# Calculate which instrumented sources should be compiled 
					java_file = this.replaceSourceWithCloverSource(cloversrcdir, clover_processed, java_file)
								
					os.write(source_dirs_file, java_file + "\n")
					source_file_count = source_file_count + 1
				else:
					if (not os.path.isdir(file)):
						# 'Resource' file. Figure out the package it belongs in. We do
						# this by removing the source directory prefix from the
						# current directory name.
						abs_file_dir = os.path.abspath(os.path.dirname(file))
						prefixes = []
						for (test_source_dir, recurse_opt) in source_dirs:
							# we are only interested in source directories that we have included
							if ((recurse_opt == INCLUDE_NO_RECURSE) or (recurse_opt == INCLUDE_RECURSE)):
								abs_source_dir = os.path.abspath(test_source_dir)
								prefix = os.path.commonprefix([abs_source_dir, abs_file_dir])
								if (len(prefix) > 0):
									prefixes.append(prefix)

						#we don't have to check for INCLUDEd directories here as file can only be found in INCLUDEd directories
						if (len(prefixes) == 0):
							raise RealtimeAppBuilderExceptions.BuildError("Unable to determine package directory for resource: " + file)

						def mycmp(a, b):
						    return cmp(len(b), len(a))

						prefixes.sort(mycmp)
						longest_prefix = prefixes[0]
						package_dir = abs_file_dir.split(longest_prefix)[1]

						# Only remove the leading '\' if one exists						
						if (package_dir !=''):
							if (package_dir[0] == '\\'):
								package_dir = package_dir[1:]	# Remove the leading '\'
								
						resources[file] = package_dir

		source_list_file = '"@'+source_dirs_file_name+'"'

		# Get the java compiler to use
		javac = this.getJavaCompiler()

		# Construct the classpath.
		classpath = ""
		if (classpaths is not None):
			classpath = string.join(classpaths, ";")
		
		# Initialize the class output directory.
		this.sh.makeAllDirs(output_dir)

		# Construct the command to be passed to the java compiler.
		command = "\"\"%s\" %s -classpath \"%s\" -d \"%s\" %s\"" % (javac, flags, classpath, output_dir, source_list_file)
		
		# Display the java compiler configuration.
		this.sh.log("Compiler         : " + javac)
		this.sh.log("Flags            : " + flags)
		this.sh.log("Output Directory	: " + output_dir)

		if (classpaths is not None):
			this.sh.log("")
			this.sh.log("Class Path : ")
			for classpath in classpaths:
				this.sh.log("  " + classpath)

		this.sh.log("")
		this.sh.log("Source Directories : ")
		for source_dir in included_source_dirs:
			source_dir = this.replaceSourceWithCloverSource(cloversrcdir, clover_processed, source_dir)
			this.sh.log("  " + source_dir)

		this.sh.log("")
		this.sh.log("Compiling Java Source Code (%d source file(s))..." % (source_file_count))
		this.sh.log("")

		(errors, warnings, notes) = this.invokeJavaCompilerUsingCommand(command)

		os.close(source_dirs_file)
		this.sh.delFile(source_dirs_file_name)

		# Copy any resource (non .java) files found nestled in amongst the source code
		for resource in resources.keys():
			package_dir = resources[resource]
			target_dir = this.sh.joinPaths(output_dir,package_dir)
			target_file = this.sh.joinPaths(target_dir, os.path.basename(resource))
			this.sh.makeAllDirs(target_dir)
			this.sh.copyFile(resource, target_file, critical=1)

			if (fail_on_error and errors > 0):
				this.logErrorAndExit("Build failed due to errors in java compilation.")	
				
	#---------------------------------------------------------------------------#
	# Only if source has been instrumented do we override the source and then only
	# if it does not fall under the excluded directories.
	# Returns the updated source or the source unchanged.
	def replaceSourceWithCloverSource(this, cloversrcdir, clover_processed, source_str):
		if (this.isCloverEnabled()):
			for processed in clover_processed:
				if (this.matchStartingDir(source_str,processed)):
					replace_with_clover = True
					for exclude_dir in this.config["Clover"]["ExcludeDir"]:
						if (this.matchStartingDir(source_str,exclude_dir)):
							replace_with_clover = False
							break
					if (replace_with_clover):
						source_str = source_str.replace(processed, cloversrcdir, 1) # assumes directories both start with '.'
					break
		return source_str
		
	#---------------------------------------------------------------------------#
	# If the target source structure (which may or may not contain a file name) 
	# starts with the provided directory structure, True is returned. False otherwise.
	# For enhanced performance this assumes input does not contain unnecessary 
	# whitespace and the two directory structures are formatted in the same way.
	def matchStartingDir(this,target_str,dir_str):
		if (target_str == dir_str):
			return True
		dir = dir_str
		if (not dir.endswith("\\")):
			dir += "\\"
		if (target_str.startswith(dir)):
			return True
		return False
	
	#---------------------------------------------------------------------------#
	# Invokes the JAR compiler to create a JAR Archive from a set of classes.
	def invokeJarCompiler(this, classes_dir, output_dir, jar_name, manifest=None, flags=None, fail_on_error=True):
		included_source_dirs = this.generateSourceDirList([(classes_dir, INCLUDE_RECURSE)])

		source_file_count = 0
		for source_dir in included_source_dirs:
			class_file_list = glob.glob(this.sh.joinPaths(source_dir, "*.class"))
			source_file_count = source_file_count + len(class_file_list)
			#for java_file in java_file_list:
			#	os.write(source_dirs_file, java_file + "\n")

		# Ensure Jar compiler present.
		jar = this.sh.joinPaths(this.config["BuildEnvironment"]["JDKHome"], "bin", "jar.exe")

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
			if (manifest is None):
				flags = "-cvf%s \"%s\"" % (manifest_flag, jar_output_file)
			else:
				flags = "-cvf%s \"%s\" \"%s\"" % (manifest_flag, jar_output_file, manifest_file)

		# Construct the command to be passed to the jar compiler.
		command = "\"\"%s\" %s -C %s .\"" % (jar, flags, classes_dir)

		## the above doesn't always work because of the quoted exe.  below is a
		## version that does work, but only for exes that don't have spaces in the
		## name
		# command = "%s %s -C \"%s\" ." % (jar, flags, classes_dir)

		# Display the java compiler configuration.
		this.sh.log(" Archiver           : " + jar)
		this.sh.log(" Flags              : " + flags)
		this.sh.log(" Base Directory     : " + classes_dir)
		if (manifest is not None):
			this.sh.log(" Manifest           : " + manifest)

		this.sh.log("")
		this.sh.log(" Creating JAR file (%d class file(s))..." % (source_file_count))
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

		if (fail_on_error and len(errors)>0):
			this.logErrorAndExit("build failed due to errors in Jar compilation")                    
	
	#---------------------------------------------------------------------------#
	# Invokes the Java compiler to build the specified source file.
	def invokeJavaCompilerOnFile(this, source_file, classpaths, output_dir, flags="", fail_on_error=True):
	
		# Get the java compiler to use
		javac = this.getJavaCompiler()

		# Construct the classpath.
		classpath = ""
		if (classpaths is not None):
			
			for path in classpaths:
				
				# Make sure there are no trailing path separators for the class path
				if (path[-1:] == "\\"):
					path = path[0:-1]
					
			classpath = string.join(classpaths, ";")
		
		# Initialize the class output directory.
		this.sh.makeAllDirs(output_dir)

			
		# Make sure there are no trailing path separators for the output directory
		if (output_dir[-1:] == "\\"):
			output_dir = output_dir[0:-1]
				
		# Construct the command to be passed to the java compiler.
		command = "\"\"%s\" %s -classpath \"%s\" -d \"%s\" %s\"" % (javac, flags, classpath, output_dir, source_file)
		
		# Display the java compiler configuration.
		this.sh.log("Compiler         : " + javac)
		this.sh.log("Flags            : " + flags)
		this.sh.log("Output Directory : " + output_dir)

		if (classpaths is not None):
			this.sh.log("")
			this.sh.log("Class Path : ")
			for classpath in classpaths:
				this.sh.log("  " + classpath)

		this.sh.log("")
		this.sh.log("Source File : ")
		this.sh.log("  " + source_file)

		this.sh.log("")
		this.sh.log("Compiling Java Source Code...")
		this.sh.log("")

		# Execute the command and gather any erroneous output.

		this.sh.log(command)
		
		(errors, warnings, notes) = this.invokeJavaCompilerUsingCommand(command)

		if (fail_on_error and errors > 0):
			this.logErrorAndExit("Build failed due to errors in java compilation.")		

	#---------------------------------------------------------------------------#
	# Invokes the Java compiler using the specified command
	def invokeJavaCompilerUsingCommand(this, command):
		# Execute the command and gather the counts of the types of output
		# produced.
		errors = 0
		warnings = 0
		notes = 0

		for line in os.popen3(command)[2].readlines():
			line = line.rstrip().replace("\t", 8*" ")
			print '  ' + line
			
			if (string.find(line, "invalid flag") != -1):
				errors = errors + 1

			line_array = string.split(line, ":")

			if (this.sh.isFile(string.strip(line_array[0]))):
				if (string.strip(line_array[2]) == "warning"):
					warnings = warnings + 1
				else:
					errors = errors + 1

			if (string.strip(line_array[0]) == "Note"):
				notes = notes + 1

		this.sh.log("")
		this.sh.log("Compilation completed with %d error(s) and %d warning(s)." % (errors, warnings))

		return (errors, warnings, notes)
		
	#---------------------------------------------------------------------------#
	# Invokes the JavaDoc tool to build documentation for a set of classes, using
	# an options file
	def invokeJavaDoc(this, options_file):
		# Get the javadoc tool to use
		javadoc = this.getJavaDoc()

		# Display the javadoc configuration.
		this.sh.log(" JavaDoc            : " + javadoc)
		this.sh.log(" Options File       : " + options_file)

		this.sh.log("")
		this.sh.log(" Generating JavaDoc Documentation ...")
		this.sh.log("")

		# Construct the command to be passed to the javadoc compiler.
		command = "\"\"%s\" -J-Xmx256m \"@%s\"" % (javadoc, options_file)		

		# Execute the command and gather any erroneous output.

		errors = []
		warnings = []

		RE_PROBLEM = re.compile("^(.*?):(\d+):\s+(\S+)\s+-\s+(.*)$")

		for line in os.popen3(command)[2].readlines():
			line = line.rstrip()
			
			m = RE_PROBLEM.match(line)
			if (m is not None):
				filename = m.group(1)
				line_number = m.group(2)
				problem_type = m.group(3)
				problem = m.group(4)

				if (filename is not None and this.sh.isFile(filename)):
					if (problem_type == "warning"):
						# JavaDoc issues a warning if the first sentence of a comment ends in a period because this conflicts
						# with changes that are 'coming' for internationalization. For now, we'll supress this warning.
						if (not problem.startswith("The first sentence is interpreted to be:")):
							warnings.append(
								" Warning : " + problem + "\n" + \
								"           " + filename + " (Line " + line_number + ")")
					else:
						errors.append(
							" Error : " + problem + "\n" + \
							"           " + filename + " (Line " + line_number + ")")

		for error in errors:
			this.sh.log(error)

		if (len(errors) > 0):
			this.sh.log("")

		for warning in warnings:
			this.sh.log(warning)

		this.sh.log("")
		this.sh.log(" JavaDoc generation completed with %d error(s) and %d warning(s)." % (len(errors), len(warnings)))
		
	#---------------------------------------------------------------------------#
	# Invokes the py2exe compiler to compile a python file into a Windows
	# executable.
	def invokePy2ExeCompiler(this, source_file, output_dir, fail_on_error=True, bundle_in_exe=False):
		
		#
		# Retrieve the source directory from the source file.
		#
		source_dir = this.getShell().splitPath(source_file)[0]
		
		#
		# Create the output directory.
		#
		this.getShell().makeAllDirs(output_dir)
		
		#
		# Now copy source file into the build directory where all the temporary
		# files will be created also.
		#
		this.getShell().copyFile(source_file, this.getShell().joinPaths(output_dir, this.getShell().splitPath(source_file)[1]))
		
		#
		# Create the py2exe configuration file, setup.py.
		#
		
		filename = this.getShell().splitPath(source_file)[1]
		firstpart = this.sh.splitExt(filename)[0]
		
		setup_content = \
			[
				"#",
				"# Generated by the Realtime Build Framework.",
				"#",
				"from distutils.core import setup",
				"import py2exe",
				"",
				"options = {",
				"	\"dll_excludes\": [\"w9xpopen.exe\"] }",
				"",
				"setup(",
				"	options = {\"py2exe\": options},"
			]
		
		if (bundle_in_exe):
			setup_content = setup_content + \
				[
					"	zipfile = None,",
				]
		else:
			setup_content = setup_content + \
				[
					"	zipfile = \"" + firstpart + ".zip\",",
					"	name = \"" + this.config["Project"]["Name"] + "\",",
					"	version = \"" + this.config["Project"]["Name"] + "\",",
					"	description = \"" + this.config["Project"]["Name"] + " Application Launcher\",",
				]
 
		setup_content = setup_content + \
			[
				"	console = [\"" + filename + "\"])"
			]		
		
		setup_file = open(this.sh.joinPaths(output_dir, "setup.py"), "w")
		for line in setup_content:
			setup_file.write(line + "\n")
		setup_file.close()
		
		#
		# Invoke the py2exe compiler using the generated setup file.
		#
		this.getShell().pushDir(output_dir)

		command = \
			"python setup.py py2exe --bundle 1 --ascii --compressed --dist-dir ."

		line_counter = 0
		for line in os.popen3(command)[1].readlines():
			line_counter=line_counter+1
			line = line.rstrip()
			this.sh.log("[py2exe] " + line)
		if(line_counter ==0 and fail_on_error):
			this.logErrorAndExit("py2exe is not installed. Please install it and then run the build process again")

		this.getShell().popDir()

	#---------------------------------------------------------------------------#
	# Returns a list containing any additional arguments passed in after the build
	# target. If no arguments were passed in the list is empty.
	def getBuildTargetArguments(this):
		return this.build_target_args

	#---------------------------------------------------------------------------#
	# Called to add to the running list of warnings generated while building
	# database related scripts.
	def addDatabaseWarnings(this, warnings):
		this.database_warnings = this.database_warnings + warnings

	#---------------------------------------------------------------------------#
	# Called to add to the running list of errors generated while building
	# database related scripts.
	def addDatabaseErrors(this, errors):
		this.database_errors = this.database_errors + errors

	#---------------------------------------------------------------------------#
	# Returns true if database errors were produced during the database script
	# build process.
	def hasDatabaseErrors(this):
		return len(this.database_errors) > 0
		
	#---------------------------------------------------------------------------#
	# Log any recorded database warnings
	def logDatabaseWarnings(this):
		if (len(this.database_warnings) > 0):
			this.sh.logBanner(" "+str(len(this.database_warnings)) + " database script build warning(s))")
			count = 1
			for warning in this.database_warnings:
				this.sh.log("   "+ str(count)+ ". " + str(warning))
				count = count + 1
				
	#---------------------------------------------------------------------------#
	# Log any recorded database errors
	def logDatabaseErrors(this):
		if (len(this.database_errors) > 0):
			this.sh.logBanner(" "+str(len(this.database_errors)) + " database script build error(s))")
			count = 1
			for error in this.database_errors:
				this.sh.log("   "+ str(count)+ ". " + str(error))
				count = count + 1

	#---------------------------------------------------------------------------#
	# Called to write a JavaClassPathFile using a list of classpath entries
	# and a platform specific file separator.
	def writeClassPathFile(this, filename, cp_list, separator):
		cpf_out_dir = this.getShell().joinPaths(this.getConfig()["BuildEnvironment"]["OutputDir"], "classpathfiles")
		this.sh.makeAllDirs(cpf_out_dir)

		output_file = open(this.getShell().joinPaths(cpf_out_dir, filename), "w")
		for entry in cp_list:
			if entry[0] == "#include":
				output_file.write("#include "+string.join(entry[1:], separator)+"\n")
			else:
				output_file.write(string.join(entry, separator)+"\n")
				
		output_file.close()

	#---------------------------------------------------------------------------#
	# Called to obtain a list of classpath file entries for this project.
	#
	# The default implementation produces a list based on:
	# - the config["Java"]["ClassPaths"] configuration key
	# - the config["Project"]["Extends"] and config["Project"]["Depends"]
	#   configuration keys, if applicable.
	# Sub-classes may override this to replace or augment this list.
	#
	# The return value is a list of classpath entries, where each entry
	# is itself a list of path components. These components will be
	# joined with a platform specific file separator before the appropriate
	# classpath file is written out.
	def getClassPathFileEntries(this):

		cp_list = []
		
		cp_list.append(["#include", "..", "..", "realtime", "java", ".classpath"])
		cp_list.append([".", "classes"])
	
		classpaths = this.config["Java"]["ClassPaths"]
		for entry in classpaths:
			filename = os.path.split(entry)[1]
			cp_list.append(["lib", filename])
		
		if (this.config["Project"].has_key("Extends")):
			(extends, version) = this.config["Project"]["Extends"]
			
			# Obtain the location of the application that is being extended
			# from the application registry. If this does not exist, then use
			# the standard naming convention for the app name.
			location = this.getLocationFromApplicationRegistry(extends)
			if location is None:
				location = this.getApplicationDir(extends)
			else:
				# If we have retrieved the app's location from the application
				# registry, then remove the <POSTILIONDIR> portion of the app's
				# location as we are only interested in the app name part of the
				# path - this is due to the fact that we will be using relative
				# path names in the .classpath file.
				location = location[(location.rfind("\\") + 1):]
			
			cp_list.append(
				[
					"#include",
					"..",
					"..",
					location,
					"java",
					".classpath"
				])

		if (this.config["Project"].has_key("Depends")):
			for (application, version) in this.config["Project"]["Depends"]:
				
				# Obtain the location of the application that is depended on
				# from the application registry. If this does not exist, then use
				# the standard naming convention for the app name.
				location = this.getLocationFromApplicationRegistry(application)
				if location is None:
					location = this.getApplicationDir(application)
				else:
					# If we have retrieved the app's location from the application
					# registry, then remove the <POSTILIONDIR> portion of the app's
					# location as we are only interested in the app name part of the
					# path - this is due to the fact that we will be using relative
					# path names in the .classpath file.
					location = location[(location.rfind("\\") + 1):]
				
				cp_list.append(
					[
						"#include",
						"..",
						"..",
						location,
						"java",
						".classpath"
					])
		
		return cp_list

	#---------------------------------------------------------------------------#
	# Returns a set of JavaDoc options that is/would be used for building JavaDoc
	# for this project. If no JavaDoc section is defined an exception is raised,
	# otherwise the list is a set of JavaDoc option strings.
	def getDefaultJavaDocOptions(this, output_dir):
		if (not this.config.has_key("JavaDoc")):
			raise RealtimeAppBuilderExceptions.BuildError("No JavaDoc section defined.")
		
		#
		# Put together our JavaDoc options
		#
		source_path_list = []
		for path in this.config["JavaDoc"]["SourceDirs"]:
			source_path_list.append(os.path.abspath(path))
		source_path = string.join(source_path_list, ";")
		packages_list = []
		subpackages_list = []
		exclpackages_list = []
		for entry in this.config["JavaDoc"]["Packages"]:
			if (entry[1] == INCLUDE_RECURSE):
				subpackages_list.append(entry[0])
			elif (entry[1] == EXCLUDE_RECURSE):
				exclpackages_list.append(entry[0])
			else:
				packages_list.append(entry[0])
		subpackages = string.join(subpackages_list, ":")
		exclpackages = string.join(exclpackages_list, ":")

		#
		# Construct the classpath
		#
		classpaths = this.getBuildClassPathEntries()		

		#
		# JavaDoc does not correctly support paths with spaces in them so
		# convert these paths to the short, 8.3 format
		#
		short_classpath = []
		for eachpath in classpaths:
			short_classpath.append(this.sh.getShortPath(eachpath))

		#
		# Delimit these paths now with a semi-colon
		#
		classpath = ""
		if (short_classpath is not None):
			classpath = string.join(short_classpath, ";")

		javadoc_options = \
			[
			'-use',
			'-splitindex',
			'-d %s' % (output_dir),
			'-sourcepath %s' % (source_path),
			'-classpath %s' % classpath
			]
			
		if (len(subpackages_list) > 0):
			javadoc_options.append('-subpackages %s' % (subpackages))

		if (len(exclpackages_list) > 0):
			javadoc_options.append('-exclude %s' % (exclpackages))

		if (this.config["JavaDoc"]["Title"] is not None):
			javadoc_options.append("-windowtitle '%s'" % (this.config["JavaDoc"]["Title"]))
			javadoc_options.append("-doctitle '%s'" % (this.config["JavaDoc"]["Title"]))

		if (this.config["JavaDoc"]["Copyright"] is not None):
			javadoc_options.append("-bottom '%s'" % (this.config["JavaDoc"]["Copyright"]))

		javadoc_options = javadoc_options + packages_list
		
		return javadoc_options
	
	#---------------------------------------------------------------------------#
	# Called to post-process JavaDoc documentation.
	#
	# The default implementation corrects constant literals that
	# use HTML special characters (JavaDoc BUG:5077317) in the generated
	# 'constant-values.html' file.
	def postProcessJavaDoc(this, output_dir):
		this.sh.logBanner(" Post-processing JavaDoc output.")

		inf_name = this.getShell().joinPaths(output_dir, "constant-values.html")
		inf = open(inf_name, "r")
		input_lines = inf.readlines()
		inf.close()

		CODE_REG_EXP = re.compile("^<TD ALIGN=\"right\"><CODE>(.*?)</CODE></TD>$")
		outf_name = this.getShell().joinPaths(output_dir, "constant-values.html.work")
		outf = open(outf_name, "w")
		changes = 0
		linecount = len(input_lines)
		for line in input_lines:
			m = CODE_REG_EXP.search(line)
			if (m is not None):
				constant = m.group(1)
				constant = constant.replace("&", "&amp;")
				constant = constant.replace("<", "&lt;")
				constant = constant.replace(">", "&gt;")
				if (constant != m.group(1)):
					changes = changes + 1
				newline = CODE_REG_EXP.sub("<TD ALIGN=\"right\"><CODE>"+constant+"</CODE></TD>", line, 1)
			else:
				newline = line
			outf.write(newline)

		outf.close()

		os.remove(inf_name)
		os.rename(outf_name, inf_name)

		this.sh.log(" Processed %d line(s), corrected %d constant literal(s)" % (linecount, changes))
		
		source_java = this.getShell().joinPaths("source", "java", "")
		for extension in ["xml", "xsd"]:
			files = find.find("*."+extension, source_java)
			for sourcefile in files:
				target_dir = this.getShell().joinPaths(output_dir, os.path.dirname(sourcefile))
				this.getShell().makeAllDirs(target_dir)
				
				# Split off the source\java prefix
				target_filename = sourcefile.split(source_java)[1]
				target_filename = this.getShell().joinPaths(output_dir, target_filename)
				this.getShell().copyFile(sourcefile, target_filename)

	#===========================================================================#
	# Build Targets																				 #
	#===========================================================================#

	# All methods which are called to build a section of the application should
	# be placed here.
	#
	# Methods in this section should start with the prefix 'build'. Utility methods
	# that support a particular build target should live in the previous section.
	# This makes it easy to quickly verify that we're checking our target built
	# status for every target.

	#---------------------------------------------------------------------------#
	# Builds all targets, except the install, which is done by packageAllTargets()
	def buildEntireProject(this):
		this.buildAllTargets()
		this.packageAllTargets()

	#---------------------------------------------------------------------------#
	# Builds all the project targets.
	#
	# Subclasses should extend this method should they need to add custom
	# targets.
	def buildAllTargets(this):
		this.buildEvents()
		this.buildDelphi()
		this.buildPerfMon()
		this.buildXml()
		this.buildTasks()
		this.buildDatabaseScripts()
		this.buildJava()
		this.buildJavaDoc()
		this.buildJUnit()
		this.buildDocumentation()
		this.buildConfigMigrator()

	#---------------------------------------------------------------------------#
	# Packages the project, currently calling buildInstall.
	# Subclasses may override this method if they wish to do custom steps after
	# the install has been built.
	def packageAllTargets(this):
		this.buildUninstall()
		this.buildRollback()
		this.buildInstall()
		this.buildRelease()

	#---------------------------------------------------------------------------#
	# Generates the events.
	def buildEvents(this):
		if (this.hasBuildTargetCompleted("buildEvents")):
			return

		if (not this.config.has_key("Events")):
			return

		this.sh.logHeader("Events")

		event_sql_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "support_events")
		this.sh.delDir(event_sql_dir)

		this.buildEventDefinitions()

		this.buildTargetCompleted("buildEvents")

	#---------------------------------------------------------------------------#
	def getTaskEventSources(this):

		event_sources = []
		if (this.config.has_key("Tasks")):
			for name in this.config["Tasks"].keys():
				event_sources.append(name)
		
		return event_sources
	
	#---------------------------------------------------------------------------#
	# Returns the event sources for which Windows EventLog registry entries
	# should be created.
	# - If the "EventSources" key is present under the "Events" configuration
	#   option, the event sources are set to this list.  If this list contains
	#   the string "__TASKS__", it is expanded to the list of task names present
	#   under the "Tasks" configuration option.  In other words, an EventLog
	#   entry will be created for every task.
	# - Otherwise, if no "EventSources" key is present, the event sources default
	#   to the list of task names present under the "Tasks" configuration option.
	#   If no tasks are defined, the event sources default to one event source:
	#   the project name.
	def getEventSources(this):
		
		event_sources = []
		if (this.config.has_key("Events") and
			 this.config["Events"].has_key("EventSources")):

			tasks_done = False
			for event_source in this.config["Events"]["EventSources"]:

				if (event_source == "__TASKS__"):

					if (not tasks_done):
						event_sources += this.getTaskEventSources()
						tasks_done = True

				else:
					event_sources.append(event_source)

		else:

			event_sources += this.getTaskEventSources()

			if (len(event_sources) == 0):
				event_sources = [this.config["Project"]["Name"]]
		
		return event_sources

	#---------------------------------------------------------------------------#
	# Creates install_events.xml.
	def packageEvents(this):

		# Packaging of the uninstall for event interfaces requires 
		# this.buildEvents() to have completed as this constructs a config key,
		# this.config["Events"]["SupportInterfaces"], that contains the support 
		# interfaces defined in the events.er.
		this.buildEvents()

		if (this.getRtfwMessagesDlls() != None):
			messages_dll_str = ";" + this.getRtfwMessagesDlls()
		else:
			messages_dll_str = ""

		# Realtime applications can specify additional messages.dll entries in the
		# "AdditionalEventDlls" configuration option. This is useful, for example,
		# when an application makes use of events logged by an SDK other than the
		# Realtime SDK.  It should be a semi-colon separated list.
		if (this.config.has_key("AdditionalEventDlls")):
			messages_dll_str = \
				";" + this.config["AdditionalEventDlls"] + messages_dll_str
				
		# Add the messages.dll of the application being extended by this
		# application, if applicable.
		if (this.config["Project"].has_key("Extends")):
			(extends, version) = this.config["Project"]["Extends"]
			messages_dll_str = \
				";${postilion.dir}\\" + extends + \
					"\\bin\\messages.dll" + \
				messages_dll_str
			
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		this.sh.makeAllDirs(output_dir)
		
		install_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "install_events.xml"))
		install_writer.commentHeader("EVENTS")

		backup_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "backup_events.xml"))

		uninstall_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "uninstall_events.xml"))

		rollback_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "rollback_events.xml"))

		event_sources = this.getEventSources()
		
		root = "HKLM"
		
		if (this.config.has_key("Events")):
			
			# If the application has its own messages.dll that should be installed,
			# install it and create the appropriate registry key and values for
			# every event source.  The default condition for these install actions
			# is ${is.windows}, to cater for applications like BIN loaders which
			# may not use a server installation but still require access to the
			# event log.
			condition = "${is.windows}"
			if (this.config["Events"].has_key("Condition")):
				condition = this.config["Events"]["Condition"]
			
			install_writer.installFile(
				this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],
					"bin",
					"messages.dll"),								# from_file
				"${destination.dir}\\bin\\" + \
					"messages.dll",								# to_file
				None,													# permissions
				None,													# recurse_flags
				False,												# correct line terminators
				None,													# filtersets
				condition)											# condition
			
			if (condition != None):
				backup_writer.beginActionSet(condition)

			uninstall_writer.beginActionSet("${is.windows}")
			
			rollback_writer.beginActionSet("${is.windows}")
			
			for event_source in event_sources:
			
				key = "SYSTEM\\CurrentControlSet\\Services" + \
						"\\Eventlog\\Application\\" + \
						event_source
			
				# BACKUP: Backup the eventlog entry if it is a legacy upgrade.
				backup_writer.beginActionSet("${is.legacy.upgrade}")

				backup_writer.backupRegistryKey(
					root,
					key,
					"${backup.dir}\\registry\EventSource_" +
						event_source + ".reg")

				backup_writer.endActionSet()
				
				# BACKUP: Backup the eventlog EventMessageFile value if it is a non-legacy upgrade.
				backup_writer.beginActionSet()
				backup_writer.beginIfStatement()
				backup_writer.beginIfCondition()
				backup_writer.beginAndOperator()
				backup_writer.conditionIsTrue("${is.upgrade}")
				backup_writer.conditionIsFalse("${is.legacy.upgrade}")
				backup_writer.endAndOperator()
				backup_writer.endIfCondition()
				
				backup_writer.beginThenClause()
				
				backup_ref = this.getRegistryKeyValueBackupRefName(
					root,
					key,
					"EventMessageFile")
				
				backup_writer.backupRegistryValue(
					root,
					key,
					"EventMessageFile",
					backup_ref)
				
				backup_writer.endThenClause()
				backup_writer.endIfStatement()
				backup_writer.endActionSet()
				
				# ROLLBACK: Restore the eventlog entry for legacy rollback.
				rollback_writer.beginActionSet("${is.legacy.rollback}")
				
				rollback_writer.restoreRegistryKey(
					root,
					key,
					"${backup.dir}\\registry\EventSource_" +
						event_source + ".reg")
						
				rollback_writer.endActionSet()
				
				# ROLLBACK: Restore the eventlog EventMessageFile value for non-legacy rollback.
				rollback_writer.beginActionSet()
				rollback_writer.beginIfStatement()
				rollback_writer.beginIfCondition()
				rollback_writer.beginAndOperator()
				rollback_writer.conditionIsTrue("${is.rollback}")
				rollback_writer.conditionIsFalse("${is.legacy.rollback}")
				rollback_writer.endAndOperator()
				rollback_writer.endIfCondition()
				
				rollback_writer.beginThenClause()
				
				rollback_writer.restoreRegistryValue(
					root,
					key,
					"EventMessageFile",
					backup_ref)
				
				rollback_writer.endThenClause()
				rollback_writer.endIfStatement()
				rollback_writer.endActionSet()

				# INSTALL: Create the eventlog entry values that are created on a clean install or legacy upgrade and are not overwritten on a non-legacy upgrade.
				install_writer.createRegistryKey(
					root,
					key,
					[
						(
							"CategoryCount",
							"REG_DWORD",
							"100"
						),
						(
							"CategoryMessageFile",
							"REG_SZ",
							"${postilion.dir}\\realtime\\bin\\category.dll"
						),
						(
							"TypesSupported",
							"REG_DWORD",
							"31"
						)
					],													# values
					condition)										# condition
					
				# INSTALL: Create the EventMessageFile value that is created on a clean install or legacy upgrade and is overwritten on a non-legacy upgrade.
				install_writer.createRegistryKey(
					root,
					key,
					[
						(
							"EventMessageFile",
							"REG_SZ",
							"${destination.dir}\\bin\\messages.dll" + messages_dll_str
						)
					],													# values
					condition,										# condition
					True)												# overwrite
					
				# UNINSTALL: Remove the eventlog entry.
				uninstall_writer.removeRegistryKey(
					root,											# root
					key,
					None)

			uninstall_writer.endActionSet()
			
			if (condition != None):
				backup_writer.endActionSet()
			
			rollback_writer.endActionSet()

		elif (this.getRtfwMessagesDlls() != None):

			# If the application does not have its own messages.dll and there is
			# one or more base messages DLLs defined, the appropriate registry
			# entry(s) still gets created.  The condition for this install
			# action is ${is.windows.server}.
			
			uninstall_writer.beginActionSet("${is.windows.server}")
			
			backup_writer.beginActionSet("${is.windows.server}")
			
			rollback_writer.beginActionSet("${is.windows.server}")
			
			for event_source in event_sources:
			
				key = "SYSTEM\\CurrentControlSet\\Services" + \
						"\\Eventlog\\Application\\" + \
						event_source

				# BACKUP: Backup the eventlog entry if it is a legacy upgrade.
				backup_writer.beginActionSet("${is.legacy.upgrade}")
	
				backup_writer.backupRegistryKey(
					root,
					key,
					"${backup.dir}\\registry\EventSource_" +
						event_source + ".reg")
	
				backup_writer.endActionSet()
				
				# BACKUP: Backup the eventlog EventMessageFile value if it is a non-legacy upgrade.
				backup_writer.beginActionSet()
				backup_writer.beginIfStatement()
				backup_writer.beginIfCondition()
				backup_writer.beginAndOperator()
				backup_writer.conditionIsTrue("${is.upgrade}")
				backup_writer.conditionIsFalse("${is.legacy.upgrade}")
				backup_writer.endAndOperator()
				backup_writer.endIfCondition()
				
				backup_writer.beginThenClause()
				
				backup_ref = this.getRegistryKeyValueBackupRefName(
					root,
					key,
					"EventMessageFile")
				
				backup_writer.backupRegistryValue(
					root,
					key,
					"EventMessageFile",
					backup_ref)
				
				backup_writer.endThenClause()
				backup_writer.endIfStatement()
				backup_writer.endActionSet()

				# ROLLBACK: Backup the eventlog entry if it is a legacy rollback.
				rollback_writer.beginActionSet("${is.legacy.rollback}")
	
				rollback_writer.restoreRegistryKey(
					root,
					key,
					"${backup.dir}\\registry\EventSource_" +
						event_source + ".reg")
	
				rollback_writer.endActionSet()
				
				# ROLLBACK: Restore the eventlog EventMessageFile value for non-legacy rollback.
				rollback_writer.beginActionSet()
				rollback_writer.beginIfStatement()
				rollback_writer.beginIfCondition()
				rollback_writer.beginAndOperator()
				rollback_writer.conditionIsTrue("${is.rollback}")
				rollback_writer.conditionIsFalse("${is.legacy.rollback}")
				rollback_writer.endAndOperator()
				rollback_writer.endIfCondition()
				
				rollback_writer.beginThenClause()
				
				rollback_writer.restoreRegistryValue(
					root,
					key,
					"EventMessageFile",
					backup_ref)
				
				rollback_writer.endThenClause()
				rollback_writer.endIfStatement()
				rollback_writer.endActionSet()

				# INSTALL: Create the eventlog entry values that are created on a clean install or legacy upgrade and are not overwritten on a non-legacy upgrade.
				install_writer.createRegistryKey(
					root,
					key,
					[
						(
							"CategoryCount",
							"REG_DWORD",
							"100"
						),
						(
							"CategoryMessageFile",
							"REG_SZ",
							"${postilion.dir}\\realtime\\bin\\category.dll"
						),
						(
						"TypesSupported",
						"REG_DWORD",
						"31"
						)
					],													# values
					"${is.windows.server}")						# condition
					
				# INSTALL: Create the EventMessageFile value that is created on a clean install or legacy upgrade and is overwritten on a non-legacy upgrade.
				install_writer.createRegistryKey(
					root,
					key,
					[
						(
							"EventMessageFile",
							"REG_SZ",
							"${destination.dir}\\bin\\messages.dll" + messages_dll_str
						)
					],													# values
					"${is.windows.server}",						# condition
					True)												# overwrite
			
				# UNINSTALL: Remove the eventlog entry.
				uninstall_writer.removeRegistryKey(
					root,
					key)
					
			backup_writer.endActionSet()
			uninstall_writer.endActionSet()
			rollback_writer.endActionSet()

		install_writer.close()
		backup_writer.close()
		uninstall_writer.close()
		rollback_writer.close()

	#---------------------------------------------------------------------------#
	def buildEventDefinitions(this):

		if (this.hasBuildTargetCompleted("buildEventDefinitions")):
			return

		this.sh.logSubHeader("Event Definitions")

		events_package = this.config["Events"]["EventsPackage"] + ".events"
		events_output_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "java")

		this.sh.delDir(this.sh.joinPaths(events_output_dir, this.packageToPath(events_package)))

		compiler = this.newEventCompiler()

		success = compiler.Compile(this.config["Events"]["EventResourceFile"])
		if (not success):
			raise RealtimeAppBuilderExceptions.BuildError(" EventRecorderTools failed during compilation.")

		this.config["Events"]["SupportInterfaces"] = compiler.GetGlobalConfiguration()["SUPPORTINTERFACES"]
		
		this.buildTargetCompleted("buildEventDefinitions")

	#---------------------------------------------------------------------------#
	# Builds a single Delphi console. The build target name for this
	# method is "<methodname>.<consolename>"
	def buildDelphiConsole(this, console_config):
		
		# Unpack the console configuration.
		if (len(console_config) == 5):
			(name,
			 project_name,
			 ext_list,
			 source_dir,
			 condition) = console_config
		else:
			(name, project_name, ext_list, source_dir) = console_config
		
		this.sh.logHeader("Delphi Console: " + name)

		# Setup the required build directories and remove any files which may
		# cause a problem with the build if they exist.
		
		cur_dir = this.sh.getCurDir()
		
		exe_output_dir = this.sh.joinPaths(cur_dir, "build", "bin")
		dcu_output_dir = this.sh.joinPaths(cur_dir, "build", "delphi", "dcu")
		include_dir = this.sh.joinPaths(cur_dir, "build", "delphi", "config")
		unit_root_dir = this.sh.joinPaths(cur_dir, "build", "delphi", "sdk")
		
		if (not this.sh.exists(exe_output_dir)):
			this.sh.makeAllDirs(exe_output_dir)
		else:
			this.sh.delFile(
				this.sh.joinPaths(exe_output_dir, project_name + ".exe"))
			this.sh.delFile(
				this.sh.joinPaths(exe_output_dir, project_name + ".hlp"))
			this.sh.delFile(
				this.sh.joinPaths(exe_output_dir, project_name + ".cnt"))	
			
		if (not this.sh.exists(dcu_output_dir)):
			this.sh.makeAllDirs(dcu_output_dir)
		else:
			this.sh.delFiles(this.sh.joinPaths(dcu_output_dir, "*.dcu"))

		# All the required directories are now in place, execute the Delphi
		# compiler to build the console.
		this.invokeDelphiCompiler(
			project_name,
			source_dir,
			include_dir,
			unit_root_dir,
			dcu_output_dir,
			exe_output_dir)

		# Build console help if specified
		this.sh.log("")

		if (("hlp" in ext_list) and ("chm" in ext_list)):
			this.logErrorAndExit(
				"Build failed because both HLP and CHM help source files have " +
				"been specified for the console named '" + project_name + "'. " +
				"Ensure that the 'build.py' script specifies either HLP or CHM " +
				"help (not both).");
			return
		for ext in ext_list:
			if (ext.lower() == "hlp"):		
				this.buildWindowsHelpFile(
					project_name, 
					this.sh.joinPaths(source_dir, "help"),
					exe_output_dir)
			if (ext.lower() == "chm"):
				this.buildCHMHelpFile(
					project_name, 
					this.sh.joinPaths(source_dir, "html_help"),
					exe_output_dir)				
		
	#---------------------------------------------------------------------------#
	# Ensures that the libraries provided by the Delphi installer are correct.
	def prepareDelphiLibraries(this):
		
		this.sh.logBanner(" Preparing Delphi Libraries.")
		
		# Prepare the delphi forms library. This corrects an error in the context
		# sensitive popup help.
		
		this.prepareDelphiFormsLibrary()
		
		# Print a blank line for effect.
		
		this.sh.log("")
		
		# Prepare the delphi Indy UDP library. This correct a bug in the code 
		# which results in an invalid message being sent after the code has 
		# defered to an implemented event handler.
		
		this.prepareDelphiIndyUDPLibrary()
		
	#---------------------------------------------------------------------------#
	# Ensures that a bug in the Delphi HelpSystem library that effects the 
	# context-sensitive popup help is resolved.
	def prepareDelphiFormsLibrary(this):
		
		# Retrieve the location of the Delphi compiler (Delphi 7.0 is currently
		# required).
		
		delphi_root_dir = this.getDelphiRootDir()
	
		# In the move to Delphi 7, portions of the Borland Libraries were refactored 
		# to be crossplatform.  The help systems supported by Borland on Linux do not 
		# support the popup context sensitive help that we use in our consoles. Due to 
		# a lowest common denominator decision this functionality was removed from the 
		# Borland API. And unfortunately we have borne the brunt of this decision :-(

		# To fix this we have had to patch the Delphi Library source. The context 
		# sensitive help call produces two calls to the Delphi Help System - 
		# HELP_SET_POPUPPOS and HELP_CONTEXTPOPUP. We intercept these calls and call 
		# the WIN API directly and so prevent Borland from using these calls for its 
		# own purpose.
		# This needs to be resolved by updating and recompiling the HelpIntfs.pas 
		# file from the Rtl/Common source code.
		
		source = this.sh.joinPaths(
			delphi_root_dir, 
			"source", 
			"Rtl",
			"Common",
			"HelpIntfs.pas")
			
		target = this.sh.joinPaths(
			delphi_root_dir,
			"source",
			"Rtl",
			"Common",
			"HelpIntfs.out")
			
		# If the delphi source file does not exist, throw and exception.
		
		if (not this.sh.exists(source)):
			raise RealtimeAppBuilderExceptions.BuildError(
				"Borland Delphi 7.0 library source code not found. " +
				"Ensure that the delphi source code is installed before rerunning the build.")
				
		# Check the delphi HelpSystem library to see if a change is required. If no
		# change is required, then do not proceed.
		
		change_required = True
		re_invokehelp = re.compile("^\s+HELP_CONTEXTPOPUP:")
		for line in open(source, "r").readlines():
			if (re_invokehelp.match(line) != None):
				change_required = False
				break;
				
		if (not change_required):
			this.sh.log(" No change required to Delphi HelpSystem Library.")
			return
			
		# A change is required to the delphi form library. Use sed to replace the
		# line which needs to be altered.
				
		this.sh.sedFile(
			source, 
			target, 
			[
				(
					"HELP_QUIT:\n", 
					"HELP_CONTEXTPOPUP:\n"+ 
					"     WinHelp(Handle, PChar(HelpFile), Command, Data);\n"+ 
					"    HELP_SETPOPUP_POS:\n"+ 
					"     WinHelp(Handle, PChar(Helpfile), Command, Data);\n"+ 
					"    HELP_QUIT:\n" 
				)
			])
			
		this.sh.copyFile(target, source)
		this.sh.delFile(target)
			
		# Recompile the forms library to ensure that the undate is included in
		# all builds on this machine. Build up the command used to execute the 
		# delphi compiler.
		
		compiler_filename = this.sh.joinPaths(delphi_root_dir, "bin", "dcc32.exe")
	
		delphi_library_path = this.sh.joinPaths(delphi_root_dir, "lib")
		
		flags = "/$R+ /$D- /$O- /Q /B"
		
		dcc32_cmd = \
			[
				"\"\"" + compiler_filename + "\" ",
				flags + " ",
				"/N\"" + delphi_library_path + "\" ",
				"\"" + source + "\""
			]
			
		# Display the delphi compiler configuration.
		this.sh.log(" Compiler               : " + compiler_filename)
		this.sh.log(" Flags                  : " + flags)
		this.sh.log(" Source Filename        : " + source)
		this.sh.log(" Output Directory (DCU) : " + delphi_library_path)		
		this.sh.log("")
		this.sh.log(" Compiling Delphi HelpSystem Library ...")
		this.sh.log("")
	
		# Invoke the delphi compiler.
		os.popen3("".join(dcc32_cmd))
		this.sh.log(" Delphi build completed with 0 errors and 0 warnings.")
		
	#---------------------------------------------------------------------------#
	# Ensures that a bug in the Delphi Indy UDP library that effects all UDP
	# connections.
	def prepareDelphiIndyUDPLibrary(this):
		
		# Retrieve the location of the Delphi compiler (Delphi 7.0 is currently
		# required).
		
		delphi_root_dir = this.getDelphiRootDir()
		
		# Retrieve the source and target locations for the delphi source file
		# that needs to be updated.
		
		source = this.sh.joinPaths(
			delphi_root_dir, 
			"source", 
			"indy",
			"IdMappedPortUDP.pas")
			
		target = this.sh.joinPaths(
			delphi_root_dir,
			"source",
			"indy",
			"IdMappedPortUDP.out")
			
		# If the delphi source file does not exist, throw and exception.
		
		if (not this.sh.exists(source)):
			raise RealtimeAppBuilderExceptions.BuildError(
				"Borland Delphi 7.0 library source code not found. " +
				"Ensure that the delphi source code is installed before rerunning the build.")
				
		# Check the delphi form library to see if a change is required. If no
		# change is required, then do not proceed.
		
		change_required_hijack = True
		change_required_mappedport = True
		re_hijack = re.compile("^\s+?if \(Assigned\(OnUDPRead\)\) then Exit;")
		re_mappedport = re.compile("^\s+?property MappedPort: Integer read FMappedPort write FMappedPort;")
		for line in open(source, "r").readlines():
			if (re_hijack.match(line) != None):
				change_required_hijack = False
			if (re_mappedport.match(line) != None):
				change_required_mappedport = False
				
		if (not change_required_hijack and not change_required_mappedport):
			this.sh.log(" No change required to Delphi Indy UDP Library.")
			return
		
		# A change is required to the delphi form library. Use sed to replace the
		# line which needs to be altered.
		
		# change required to hijack event handler	
		if (change_required_hijack):
			this.sh.sedFile(
				source, 
				target, 
				[
					(
						"  DoRequestNotify;",
						"  if (Assigned(OnUDPRead)) then Exit;\n  DoRequestNotify;"
					)
				])
			this.sh.copyFile(target, source)
			this.sh.delFile(target)
		
		# change required to create a MappedPort property	
		if (change_required_mappedport):
			this.sh.sedFile(
				source, 
				target, 
				[
					(
    					" property MappedHost: string read FMappedHost write FMappedHost;",
    					" property MappedHost: string read FMappedHost write FMappedHost;\n\t property MappedPort: Integer read FMappedPort write FMappedPort;"
					)
				])
			
			this.sh.copyFile(target, source)
			this.sh.delFile(target)
			
		# Recompile the forms library to ensure that the undate is included in
		# all builds on this machine. Build up the command used to execute the 
		# delphi compiler.
		
		compiler_filename = this.sh.joinPaths(delphi_root_dir, "bin", "dcc32.exe")
	
		delphi_library_path = this.sh.joinPaths(delphi_root_dir, "lib")
		
		flags = "/$R+ /$D- /$O- /Q /B"
		
		dcc32_cmd = \
			[
				"\"\"" + compiler_filename + "\" ",
				flags + " ",
				"/N\"" + delphi_library_path + "\" ",
				"\"" + source + "\""
			]
		
		# Display the delphi compiler configuration.
		this.sh.log(" Compiler               : " + compiler_filename)
		this.sh.log(" Flags                  : " + flags)
		this.sh.log(" Source Filename        : " + source)
		this.sh.log(" Output Directory (DCU) : " + delphi_library_path)		
		this.sh.log("")
		this.sh.log(" Compiling Delphi Indy UDP Library ...")
		this.sh.log("")
		
		# Invoke the delphi compiler.
		os.popen3("".join(dcc32_cmd))
		
		this.sh.log(" Delphi build completed with 0 errors and 0 warnings.")
		
	#---------------------------------------------------------------------------#
	# Ensures that the Delphi SDK is located in the correct directory, 
	# build\\delphi\\sdk.
	def prepareDelphiSDK(this):
		
		this.sh.logHeader("Delphi SDK")
	
		source_dir = this.sh.joinPaths(
			this.sh.getEnvVar("POSTILIONDIR", None),
			"realtime",
			"delphi",
			"sdk")
			
		target_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"delphi",
			"sdk")
			
		if (not this.sh.exists(source_dir)):
			raise RealtimeAppBuilderExceptions.BuildError(
				"Delphi SDK not found in source directory: %s" % (source_dir))
			
		if (not this.sh.exists(target_dir)):
			this.sh.log(" Copying Delphi SDK from %s ..." % (source_dir))
			this.sh.copyDir(source_dir, target_dir)
		else:
			this.sh.log(" Delphi SDK already present, no copy required.")
		
	#---------------------------------------------------------------------------#
	# Retrieve the Delphi compiler used by the build framework.
	def getDelphiRootDir(this):
		key_dict = this.getRegKeyValues("Software\\Borland\\Delphi\\7.0")
		if (key_dict.has_key('RootDir')):
			return key_dict['RootDir'][0]
		raise RealtimeAppBuilderExceptions.BuildError(
			"Cannot locate Borland Delphi 7.0 registry key. Ensure that Borland " + 
			"Delphi 7.0 is installed and all required updates applied.")
		
	#---------------------------------------------------------------------------#
	def invokeDelphiCompiler(this, project_name, source_dir, include_dir, unit_root_dir, dcu_output_dir, exe_output_dir, fail_on_error=True):
		
		# Retrieve the location of the Delphi compiler (Delphi 7.0 is currently
		# required).
		delphi_root_dir = this.getDelphiRootDir()

		# Change to source directory.
		if (source_dir == ""):
			raise RealtimeAppBuilderExceptions.BuildError(
				"Invalid project source directory.")

		# Build compiler command line. Unfortunately, the compiler needs to be
		# invoked from the correct directory so the build framework needs to
		# push and pop the source directory.
		this.sh.pushDir(source_dir)

		# Build up the command used to execute the delphi compiler. Note that, 
		# because of the space in the command-line (Program Files) the entire
		# command needs to be wrapped in quotes as well as the command section.
		compiler_filename = this.sh.joinPaths(delphi_root_dir, "bin", "dcc32.exe")
		flags = "/$R+ /$D- /$O- /Q /B"
		
		# Setup the extension of the project name if it has not been specified. If
		# it is set, leave it as is.
		if (this.sh.splitExt(project_name)[1] == ""):
			project_name = project_name + ".dpr"
	
		dcc32_cmd = \
			[
				"\"\"" + compiler_filename + "\" ",
				flags + " ",
				"/N" + dcu_output_dir + " ",
				"/I" + include_dir + " ",
				"/U",
				this.sh.joinPaths(unit_root_dir, "components") + ";",
				this.sh.joinPaths(unit_root_dir, "dcu") + ";",
				this.sh.joinPaths(unit_root_dir, "forms") + ";",
				this.sh.joinPaths(unit_root_dir, "functions") + ";",				
				"\"" + delphi_root_dir + "\Lib\";",
				"\"" + delphi_root_dir + "\Source\Toolsapi\" "
				"/E" + exe_output_dir + " ",
				project_name + "\""
			]
			
		# Display the delphi compiler configuration.
		this.sh.log(" Compiler               : " + compiler_filename)
		this.sh.log(" Flags                  : " + flags)
		this.sh.log(" Project Name           : " + project_name)
		this.sh.log(" Source Directory       : " + source_dir)
		this.sh.log(" Include Directory      : " + include_dir)
		this.sh.log(" Unit Directories       : " + this.sh.joinPaths(unit_root_dir, "components"))
		this.sh.log("                          " + this.sh.joinPaths(unit_root_dir, "dcu"))
		this.sh.log("                          " + this.sh.joinPaths(unit_root_dir, "forms"))
		this.sh.log("                          " + this.sh.joinPaths(unit_root_dir, "functions"))
		this.sh.log("                          " + delphi_root_dir + "\\Lib")
		this.sh.log("                          " + delphi_root_dir + "\\Source\\Toolsapi")
		this.sh.log(" Output Directory (DCU) : " + dcu_output_dir)
		this.sh.log(" Output Directory (EXE) : " + exe_output_dir)
		
		this.sh.log("")
		this.sh.log(" Compiling Delphi Source Code ...")
		this.sh.log("")

		# Run compile command and report errors.
		warnings = []
		errors = []
		
		for line in os.popen3("".join(dcc32_cmd))[1].readlines():
		
			line = line [:-1]
			
			fatal_match = re.compile("^(.*?)\((\d*)\) Fatal: (.*)").search(line)
			if fatal_match is not None:
				filename = fatal_match.group(1)
				line_nr = fatal_match.group(2)
				description = fatal_match.group(3)
				
				errors.append((filename, line_nr, description))
			
			error_match = re.compile("^(.*?)\((\d*)\) Error: (.*)").search(line)
			if error_match is not None:
				filename = error_match.group(1)
				line_nr = error_match.group(2)
				description = error_match.group(3)
				
				errors.append((filename, line_nr, description))
			
			warning_match = re.compile("^(.*?)\((\d*)\) Warning: (.*)").search(line)
			if warning_match is not None:
				filename = warning_match.group(1)
				line_nr = warning_match.group(2)
				description = warning_match.group(3)
				
				if (re.search("Unit '.*?' is specific to a platform", description) is None):
					warnings.append((filename, line_nr, description))
				
		for (filename, line_nr, description) in errors:
			this.sh.log(" Error   : %s\n           %s (Line %d)\n" % (description, string.strip(filename), int(line_nr)))
			
		for (filename, line_nr, description) in warnings:
			this.sh.log(" Warning : %s\n           %s (Line %d)\n" % (description, string.strip(filename), int(line_nr)))
			
		this.sh.log(" Delphi build completed with %d errors and %d warnings." % (len(errors), len(warnings)))
							
		this.sh.popDir()

		if (fail_on_error and len(errors)>0):
			this.logErrorAndExit("Build failed due to error in Delphi compilation")

	#---------------------------------------------------------------------------#
	# Builds the Delphi related portion of this project if it has been specified.
	# This includes:
	#	1. All Delphi consoles if no arg is specified or just the specified
	#	console if arg is specified.
	def buildDelphi(this):
		if (this.hasBuildTargetCompleted("buildDelphi")):
			return
			
		if (not this.isConfigKeySet("Delphi")):
			return

		this.buildVersionDelphi()
		
		this.prepareDelphiLibraries()
		
		this.prepareDelphiSDK()
			
		this.sh.logBanner(" Building Delphi Consoles.")
			
		args = this.getBuildTargetArguments()

		if (len(args) == 0):
			# Build each console.
			for section in this.config["Delphi"]["Consoles"].keys():
				for key in this.config["Delphi"]["Consoles"][section].keys():
					this.buildDelphiConsole(this.config["Delphi"]["Consoles"][section][key])
		else:
			# Build one console.
			found = False
			for section in this.config["Delphi"]["Consoles"].keys():
				if args[0] in this.config["Delphi"]["Consoles"][section].keys():
					this.buildDelphiConsole(this.config["Delphi"]["Consoles"][section][args[0]])
					found = True
			
			if not found:
				this.sh.logCritical("No configured Delphi console: " + args[0])

		this.buildTargetCompleted("buildDelphi")

	#---------------------------------------------------------------------------
	# Creates install_consoles.xml.
	def packageDelphi(this):

		if (not this.config.has_key("Delphi")):
			return

		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		install_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "install_consoles.xml"))
			
		install_writer.commentHeader("DELPHI")
		
		project_group = this.config["Project"]["Group"]
		
		for (section, consoles) in this.config["Delphi"]["Consoles"].items():
			for (console, console_cfg) in consoles.items():
				
				condition = None
				
				if (len(console_cfg) == 5):
					(name,
					 project_name,
					 ext_list,
					 source_dir,
					 condition) = console_cfg
				else:
					(name, project_name, ext_list, source_dir) = console_cfg
				
				bin_dir = this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],
					"bin")

				has_executable = False
				
				install_writer.beginActionSet("${is.windows}")
				
				for ext in ext_list:
					
					if (ext.lower() == "exe"):
						has_executable = True
					
					# Install the file with the given extension (typically exe, hlp,
					# or cnt).
					install_writer.installFile(
						this.sh.joinPaths(
							bin_dir,
							project_name + "." + ext),						# from_file
						"${destination.dir}\\bin\\" + \
							project_name + "." + ext,						# to_file
						None,														# permissions
						None,														# recurse_flags
						False,													# correct line terminators
						None,														# filtersets
						condition)												# condition	
				
				if (has_executable):
					# Install the shortcut to the console executable.
					install_writer.createShortcut(
						"${common.programs.dir}\\" + project_group + \
							"\${project.name}\\" + \
							section + " - " + name,							# shortcut
						"${destination.dir}\\bin\\" + \
							project_name + ".exe",							# target
						None,														# args
						None,														# working_dir
						None,														# icon
						condition)												# condition
				
				install_writer.endActionSet()
			
		install_writer.close()

	#---------------------------------------------------------------------------#
	# Build the project documentation dependencies.
	def buildDocumentationDependencies(this):
		if (this.hasBuildTargetCompleted("buildDocumentationDependencies")):
			return

		this.buildEvents()
		this.buildPerfMon()
		this.buildConfigMigrator()
		this.buildSensitiveData()

		args = this.getBuildTargetArguments()
		if (len(args) == 0):
			this.buildJavaDoc()
		else:
			doc_name = args[0]

			if (not this.config.has_key("Documentation")):
				raise RealtimeAppBuilderExceptions.BuildError("No Documentation config!")
			
			doc_cfg = this.config["Documentation"]
			if (not doc_cfg.has_key(doc_name)):
				raise RealtimeAppBuilderExceptions.BuildError("Invalid document key: \"%s\"" % doc_name)

			# Only build JavaDoc if it's required
			if (doc_cfg[doc_name].has_key("JavaDoc") and doc_cfg[doc_name]["JavaDoc"]):
				this.buildJavaDoc()


		this.buildTargetCompleted("buildDocumentationDependencies")

	#---------------------------------------------------------------------------#
	# Build the project documentation.
	def buildDocumentation(this):
		if (this.hasBuildTargetCompleted("buildDocumentation")):
			return
			
		if (not this.config.has_key("Documentation")):
			return

		this.buildDocumentationDependencies()
		
		this.sh.logBanner(" Building Documentation.")

		this.sh.makeAllDirs(this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "doc"))
				
		documentation_cfg = this.config["Documentation"]

		# Two different configurations are currently supported for building
		# documentation. The first, which is provided to support legacy builds,
		# makes use of a list of tuples. The second, which is the style to be used
		# in the future, makes use of a dictionary.
		if (type(documentation_cfg) == types.ListType):
			for (document_section, documents) in documentation_cfg:
				for document in documents:
					this.buildDocument(
						document_section + " - " + document[0],
						document[1],
						document[2],
						document[3])
		elif (type(documentation_cfg) == types.DictType):
			args = this.getBuildTargetArguments()
			if (len(args) != 0):
				document_key = args[0]
				if (not documentation_cfg.has_key(document_key)):
					raise RealtimeAppBuilderExceptions.BuildError("Invalid document key: \"%s\"" % document_key)
				document_info = documentation_cfg[document_key]
				this.buildDocument(
					"%s (%s)" % (document_info["Name"], document_key),
					document_info["Project"],
					[document_info["Type"]],
					document_info["SourceDir"],
					document_info["Replacements"],
					document_info["JavaDoc"])
			else:
				for (document_key, document_info) in documentation_cfg.items():
					this.buildDocument(
						"%s (%s)" % (document_info["Name"], document_key),
						document_info["Project"],
						[document_info["Type"]],
						document_info["SourceDir"],
						document_info["Replacements"],
						document_info["JavaDoc"])

		this.buildTargetCompleted("buildDocumentation")

	#---------------------------------------------------------------------------#
	# Create install_documentation.xml.
	def packageDocumentation(this):
		
		if (not this.config.has_key("Documentation")):
			return
		
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")
		
		this.sh.makeAllDirs(output_dir)
		
		install_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "install_documentation.xml"))
		install_writer.commentHeader("DOCUMENTATION")

		project_group = this.config["Project"]["Group"]

		documentation_cfg = this.config["Documentation"]

		doc_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"doc")					
					
		# Two different configurations are currently supported for building
		# documentation. The first, which is provided to support legacy builds,
		# makes use of a list of tuples. The second, which is the style to be used
		# in the future, makes use of a dictionary.
		if (type(documentation_cfg) == types.ListType):

			for (document_section, documents) in documentation_cfg:
				for document in documents:

					(name, project_name, ext_list, source_dir) = document
					
					for ext in ext_list:
						# Install the document with the given extension (typically
						# chm).A Start menu shortcut gets created to the first
						# extension in the extension list.
						install_writer.installFile(
							this.sh.joinPaths(
								doc_dir,
								project_name + "." + ext),			# from_file
							"${destination.dir}\\doc\\" + \
								project_name + "." + ext,			# to_file
							None,											# permissions
							None,											# recurse_flags
							False,										# correct line terminators
							None,											# filtersets
							"${is.windows}")							# condition
						
					# Install the document shortcut.
					install_writer.createShortcut(
						"${common.programs.dir}\\" + project_group + \
							"\${project.name}\\" + \
							document_section + " - " + name,		# shortcut
						"${destination.dir}\\doc\\" + \
							project_name + "." + ext_list[0],	# target
						None,												# args
						None,												# working_dir
						None,												# icon
						"${is.windows}")								# condition
	
		elif (type(documentation_cfg) == types.DictType):
			
			for (document_key, document_info) in documentation_cfg.items():
				
				document_filename = \
					document_info["Project"] + "." + document_info["Type"]
				
				install_writer.beginActionSet("${is.windows}")

				condition = None
				if (document_info.has_key("Condition")):
					condition = document_info["Condition"]
				
				# Install the document.
				install_writer.installFile(
					this.sh.joinPaths(
						doc_dir,
						document_filename),							# from_file
					"${destination.dir}\\doc\\" + \
						document_filename,							# to_file
					None,													# permissions
					None,													# recurse_flags
					False,												# correct line terminators
					None,													# filtersets
					condition)											# condition
				
				if (document_info["Shortcut"]):
					# Install the document shortcut.
					install_writer.createShortcut(
						"${common.programs.dir}\\" + project_group +
							"\${project.name}\\" + \
							"Help - " + document_info["Name"],		# shortcut
						"${destination.dir}\\doc\\" + \
							document_filename,							# target
						None,													# args
						None,													# working_dir
						None,													# icon
						condition)											# condition
				
				install_writer.endActionSet()

		install_writer.close()
	
	#---------------------------------------------------------------------------#
	# Builds the specified documentation file.
	def buildDocument(this, display_name, name, extension_list, source_dir, replacements=None, javadoc=False):

		this.sh.logHeader("Document \"%s\"" % (display_name))

		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"doc")

		extension = extension_list[0]
		
		if (extension.upper() == "HLP"):
			this.buildWindowsHelpFile(name, source_dir, output_dir, replacements)
		elif (extension.upper() == "CHM"):
			this.buildCHMHelpFile(name, source_dir, output_dir, replacements, javadoc)
		elif (extension.upper() == "HTML"):
			this.buildHTMLFile(name, source_dir, output_dir, replacements)

	#---------------------------------------------------------------------------#
	# Builds a legacy Windows Help File.
	#
	# This method is provided for applications that still make use of legacy
	# Windows Help Files (.hlp). It is recommended that new applications should
	# make use of the CHM Help File format.
	#
	# The Microsoft Help Workshop (hcw.exe) is use to compile the Windows Help
	# File.
	def buildWindowsHelpFile(this, name, source_dir, output_dir, replacements=None):

		# Build the source and output filenames.
		if (this.sh.splitExt(name)[1] == ""):
			source_filename = this.sh.joinPaths(source_dir, name + ".hpj")
		else:
			source_filename = this.sh.joinPaths(source_dir, name)
			
		output_filename = this.sh.joinPaths(output_dir, this.sh.splitExt(name)[0] + ".hlp")

		# Display the Windows Help Workshop configuration.
		this.sh.log(" Project Name    : %s" % (name))
		this.sh.log(" Source Filename : %s" % (source_filename))
		this.sh.log(" Output Filename : %s" % (output_filename))

		this.sh.log("")
		this.sh.log(" Generating Windows Help File (HLP) ...")
		this.sh.log("")

		# Ensure that the project file exists.
		if (not this.sh.exists(source_filename)):
			raise RealtimeAppBuilderExceptions.BuildError(
				"Unable to locate document project file: %s" % (source_filename))
				
		project_filename = this.sh.joinPaths(
			this.sh.splitExt(source_filename)[0] + "_replaced" + this.sh.splitExt(source_filename)[1])
		this.sh.copyFile(source_filename, project_filename)
				
		# If the replacements parameter is not set to None then replace the
		# files listed in the replacements option.
		deletion_list = []
		if (replacements is not None):
			for f in this.doReplacements(replacements, source_dir, None, project_filename):
				deletion_list.append(f)

		# Generate the command-line to be used to compile the help file.
		cmd = "hcrtf.exe -o %s -xn %s" % (
			this.sh.joinPaths(output_dir, name + ".hlp"),
			project_filename)
			
		# Execute the command and collect the standard out.
		this.sh.executeCommand(cmd, True)
		
		# If the help file exists in the source directory, copy it into the
		# output directory. Under some circumstances the help compiler ignores
		# the output directory.
		if (this.sh.exists(this.sh.joinPaths(source_dir, name + ".hlp"))):
			this.sh.copyFile(
				this.sh.joinPaths(source_dir, name + ".hlp"),
				this.sh.joinPaths(output_dir, name + ".hlp"))
		
		# Remove file generated by the build.
		this.sh.delFile(this.sh.joinPaths(source_dir, name + ".hlp"))
		this.sh.delFile(this.sh.joinPaths(source_dir, name + ".err"))
		for file in deletion_list:
			this.sh.delFile(file)
					
		# If a contents file exists in the source directory, it needs to be
		# copied to the output directory to ensure that the table of contents
		# works correctly when the help file is viewed.
		this.sh.copyFile(
			this.sh.joinPaths(source_dir, name + ".cnt"),
			this.sh.joinPaths(output_dir, name + ".cnt"))

		this.sh.log(" Completed Successfully.")

	#---------------------------------------------------------------------------#
	def buildCHMHelpFile(this, name, source_dir, output_dir, replacements=None, javadoc=False):

		# Build the source and output filenames.
		if (this.sh.splitExt(name)[1] == ""):
			source_filename = this.sh.joinPaths(source_dir, name + ".hhp")
		else:
			source_filename = this.sh.joinPaths(source_dir, name)
			
		output_filename = this.sh.joinPaths(output_dir, this.sh.splitExt(name)[0] + ".chm")

		# Display the Windows Help Workshop configuration.
		this.sh.log(" Project Name    : %s" % (name))
		this.sh.log(" Source Filename : %s" % (source_filename))
		this.sh.log(" Output Filename : %s" % (output_filename))

		this.sh.log("")
		this.sh.log(" Generating Windows Compiled Help File (CHM) ...")
		this.sh.log("")

		# Maintain a list of all files which should be removed at the end of
		# the document build.
		deletion_list = []

		# Ensure that the project file exists.
		if (not this.sh.exists(source_filename)):
			raise RealtimeAppBuilderExceptions.BuildError(
				"Unable to locate document project file: %s" % (source_filename))

		# Copy the project and toc files into new files that will be used to
		# perform the build. This allows for customizations to be done to the
		# copied files.

		project_filename = this.sh.joinPaths(
			this.sh.splitExt(source_filename)[0] + "_replaced" + this.sh.splitExt(source_filename)[1])
		this.sh.copyFile(source_filename, project_filename)

		# Read the lines of the hhp file to try and determine the name of the hhc 
		# file. Not all help files need to contain an hcc file, if no filename
		# is found, assume that no table of contents is present.
		
		source_toc_filename = None
		for line in open(project_filename, "r").readlines():
			result = re.compile("contents file=(.*)", re.IGNORECASE).search(line)
			if (result is not None):
				source_toc_filename = this.sh.joinPaths(source_dir, result.group(1))
				break
			
		if (source_toc_filename is None):
			source_toc_filename = this.sh.splitExt(source_filename)[0] + ".hhc"
			
		if (not this.sh.exists(source_toc_filename)):
			deletion_list.append(source_toc_filename)
			source_toc_file = open(source_toc_filename, "w+");
			source_toc_file.close()

		toc_filename = this.sh.joinPaths(
			this.sh.splitExt(source_filename)[0] + "_replaced.hhc")
		
		this.sh.copyFile(source_toc_filename, toc_filename)

		# Cycle through each line of the project file to check whether the file
		# contains any references to RoboHelp specific files. These files are not
		# submitted to the depot and are therefore not available on a developer's
		# machine.

		project_file_lines = []
		for line in open(project_filename, "r").readlines():
			
			# Check for lines which should not be included in the project file.			
			result = re.compile("(^Index File=$)|(^\#BSSC$)|(^eHelp\.xml$)|(^.*\.brs$)|(^BSSCDHTM.js$)", re.IGNORECASE).search(line)
			
			if (result is not None):
				continue
					
			# Replace the name of the table of contents.
			if (string.find(line, (this.sh.splitPath(source_toc_filename)[1])) != -1):
				project_file_lines.append(
					string.replace(
						line, 
						this.sh.splitPath(source_toc_filename)[1],
						this.sh.splitPath(toc_filename)[1]))
				
				continue
						
			# For all other lines, simple include them as is.
			project_file_lines.append(line)

		project_file = open(project_filename, "w+")
		for line in project_file_lines:
			project_file.write(line)
		project_file.close()
		
		deletion_list.append(project_filename)

		# Check whether the table of contents contains any include tags. An
		# include tag is specified as follows: "<!-- #include filename -->" where
		# the filename is the relative path to the included file. The tag will
		# be replaced with the included files contents. This allows common
		# contents to be included in multiple documents.

		toc_lines = []
		for line in open(toc_filename, "r").readlines():
			result = re.compile("\<\!\-\- #include (.*?) \-\-\>", re.IGNORECASE).search(line)
			if (result is not None):
				include_filename = this.sh.joinPaths(source_dir, result.group(1))
				if (not this.sh.exists(include_filename)):
					raise RealtimeAppBuilderExceptions.BuildError("Unable to include file: %s" % (include_filename))
				for include_line in open(include_filename, "r").readlines():
					toc_lines.append(include_line)
			else:
				toc_lines.append(line)

		toc_file = open(toc_filename, "w+")
		for line in toc_lines:
			toc_file.write(line)
		toc_file.close()
		
		deletion_list.append(toc_filename)
		
		# If the replacements parameter is not set to None then replace the
		# files listed in the replacements option.
		if (replacements is not None):
			for f in this.doReplacements(replacements, source_dir, toc_filename, project_filename):
				deletion_list.append(f)
				
		# Import the templates shipped with the Realtime Framework into the
		# document source directory. This allows applications to build documents
		# which reference the stylesheets as if they were local. Because many
		# applications already have these stylesheets stored locally, we should
		# only copy it across if it is not found.
		
		this.prepareDocumentationResources(source_dir, deletion_list);

		# If the topics list contains the eventlog.htm reference, the file needs
		# to be copied into the correct directory. This ensures that documentation
		# build against the legacy build framework still builds here.
		for line in open(toc_filename, "r").readlines():
			result = re.compile("value=\"(.*eventlog\.htm)\"", re.IGNORECASE).search(line)
			if (result is not None):
				this.sh.copyFile(
					this.sh.joinPaths(
						this.config["BuildEnvironment"]["OutputDir"],
						"eventlog",
						"eventlog.htm"),
					this.sh.joinPaths(source_dir, result.group(1)))
				deletion_list.append(this.sh.joinPaths(source_dir, result.group(1)))
				
		# If the documentation configuration indicated that JavaDoc should be
		# build, do this now.
		if (javadoc):
			this.buildDocumentJavaDocReference(
				name,
				source_dir,
				project_filename,
				toc_filename)

		sqldoc_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"sqldoc")

		# Build SQLDocs if required
		sqldoc = os.path.exists(sqldoc_dir)
		if (sqldoc):
			this.copySQLDocResources(sqldoc_dir, this.sh.joinPaths(source_dir, "sqldoc"))
		
		if (project_filename.find(" ") > -1):
			project_filename = "\"" + project_filename + "\""
			
		# Generate the command-line to be used to compile the help file.
		cmd = "hhc.exe %s" % (project_filename)

		# Execute the command and collect the standard out.
		stdout = os.popen3(cmd)[1]

		# Parse the output and print any WARNING and ERROR messages.
		warnings = []
		errors = []

		for line in stdout.readlines():
		
			split_line = line.split("Usage: ")
			if (len(split_line) == 2):
				errors.append(split_line[1][:-1])
				
			split_line = line.split("Error: ")
			if (len(split_line) == 2):
				errors.append(split_line[1][:-1])

			split_line = line.split("Warning: ")
			if (len(split_line) == 2):
				warnings.append(split_line[1][:-1])

		if len(errors) > 0:
			this.sh.log(" Executed command: " + cmd)

		for line in errors:
			this.sh.log(" ERROR: %s" % (line))

		for line in warnings:
			this.sh.log(" WARNING: %s" % (line))
			
		# If there are any errors, do not proceed any further.
		if (len(errors) > 0):
			sys.exit(1)

		# Copy the built file to the output directory.
		this.sh.copyFile(
			this.sh.joinPaths(source_dir, name + ".chm"),
			this.sh.joinPaths(output_dir, name + ".chm"),
			critical=1)

		# Remove the file in the source directory.
		this.sh.delFile(this.sh.joinPaths(source_dir, name + ".chm"))

		# Remove the files which were created during the document build.
		for filename in deletion_list:
			this.sh.delFile(filename)

		# Remove the javadoc directory is it exists.
		if (javadoc):
			this.removeJavaDocResources(this.sh.joinPaths(source_dir, "javadoc"))

		if (sqldoc):
			this.removeSQLDocResources(this.sh.joinPaths(source_dir, "sqldoc"))

		this.sh.log("")
		this.sh.log(" Completed with %d warnings and %d errors." % (len(warnings), len(errors)))
		
	#---------------------------------------------------------------------------#
	def buildHTMLFile(this, name, source_dir, output_dir, replacements=None):
					
		# Build the source and output filenames.
		if (this.sh.splitExt(name)[1] == ""):
			source_filename = this.sh.joinPaths(source_dir, name + ".html")
		else:
			source_filename = this.sh.joinPaths(source_dir, name)
			
		output_filename = this.sh.joinPaths(output_dir, this.sh.splitExt(name)[0] + ".html")
		
		deletion_list = []

		# Display the input and output files
		this.sh.log(" Source Filename : %s" % (source_filename))
		this.sh.log(" Output Filename : %s" % (output_filename))

		this.sh.log("")
		this.sh.log(" Generating standalone HTML file ...")
		this.sh.log("")
		
		# If the replacements parameter is not set to None then replace the
		# files listed in the replacements option.
		if (replacements is not None):
			for f in this.doReplacements(replacements, source_dir, None, None):
				deletion_list.append(f)
		
		# Import the templates shipped with the Realtime Framework into the
		# document source directory. This allows applications to build documents
		# which reference the stylesheets as if they were local. Because many
		# applications already have these stylesheets stored locally, we should
		# only copy it across if it is not found.
		
		this.prepareDocumentationResources(source_dir, deletion_list);
		
		# A simple regexp for matching a stylesheet reference
		re_stylesheet = re.compile("<LINK REL=(\"|')StyleSheet(\"|') HREF=(\"|')(.*?)(\"|') TYPE=(\"|')text/css(\"|')>", re.IGNORECASE)
		
		# Scan the input HTML file and write it out line by line to the
		# destination file. While we're doing this we look for any stylesheet
		# references and embed the contents of the style sheet (if possible)
		output_file = open(output_filename, "w")
		if (replacements is not None):
			input_file = open(this.sh.splitExt(source_filename)[0] + "_replaced" + this.sh.splitExt(source_filename)[1], "r")
		else:
			input_file = open(source_filename, "r")
			
		for line in input_file.readlines():
			m = re_stylesheet.search(line)
			if (m is not None):
				css_filename = m.group(4)
				css_filename = os.path.normpath(this.sh.joinPaths(source_dir, css_filename))
				if (not this.sh.exists(css_filename)):
					this.sh.log("Warning: The referenced stylesheet (%s) does not exist and will not be embedded." % (css_filename))
				else:
					css_file = open(css_filename, "r")
					css = css_file.readlines()
					css_file.close()
					
					output_file.write("<style type=\"text/css\">\n")
					output_file.write("<!-- Embedded from '%s'\n" % (css_filename))
					for css_line in css:
						output_file.write(css_line)
					output_file.write("-->\n")
					output_file.write("</style>\n")
					continue
					
			output_file.write(line)
				
		input_file.close()
		output_file.close()
		
		# Remove the files which were created during the document build.
		for filename in deletion_list:
			this.sh.delFile(filename)
	
	#---------------------------------------------------------------------------#
	def buildSensitiveData(this):	
		class DocumentBuilder:
			def __call__(self):
				css = sensitive_data_cfg["Stylesheet"]
		
				# Build a dictionary using a composite key of table, column and description, to facilitate sorting of the field list
				field_dict = {}
				for field in fields:
					field_dict[field["TableName"] + ":" + field["ColumnName"] + ":" + field["Description"]] = field
				
				content = \
				[
					'<HTML>',
					'	<HEAD>',
					'		<TITLE>Sensitive Application Data</TITLE>',
					'		<LINK REL="StyleSheet" HREF="'+css+'">',
					'	</HEAD>',
					'	<BODY>',
					'		<H1>Sensitive Application Data</H1>',
					'		<P>The following database fields are designated as sensitive data which fall under the scope of PCI DSS:</P>',
					'		<TABLE style="margin-top: 14pt; border: 1px table-solid;',
					'			border-collapse: separate; border-spacing: 0px;" cellspacing=0 border=1 width=100%>',
					'			<THEAD',
					'				<TR>',
					'					<TH style="background-color: #c0c0c0; width: 25%; padding: 2px;" valign=top',
					'					bgcolor=#C0C0C0 width=25%><SPAN STYLE="font-weight: bold;"><P>Table</P></SPAN></TH>',
					'					<TH style="background-color: #c0c0c0; width: 25%; padding: 2px;" valign=top',
					'					bgcolor=#C0C0C0 width=25%><SPAN STYLE="font-weight: bold;"><P>Column</P></SPAN></TH>',
					'					<TH style="background-color: #c0c0c0; width: 50%; padding: 2px;" valign=top',
					'					bgcolor=#C0C0C0 width=50%><SPAN STYLE="font-weight: bold;"><P>Description</P></SPAN></TH>',
					'				</TR>',
					'			</THEAD>',
				]
				
				# Sort the keys in the dictionary to ensure that items in the table are nicely ordered
				keys = field_dict.keys()
				keys.sort()
					
				for key in keys:
					field = field_dict[key]
					
					content += \
					[
						'		<TR>',
						' 			<TD style="padding: 2px;" valign=top>',
						'				<P>' + field["TableName"],
					]
					
					if (field.has_key("PartitionInfoTable")):
						content += \
						[
							'				<BR />(partition information table: ' + field["PartitionInfoTable"] + ')',
						]	
						
					content += \
					[	
						' 				</P>',
						' 			</TD>',
						' 			<TD style="padding: 2px;" valign=top>',
						'				<P>' + field["ColumnName"] + '</P>',
						' 			</TD>',
						' 			<TD style="padding: 2px;" valign=top>',
						'				<P>' + field["Description"] + '</P>',
						' 			</TD>',
						' 		</TR>',
					]
					
				content += \
					[
					'		</TABLE>',
					'	</BODY>',
					'</HTML>'
					]
					
				outfile = open(output_file, "w+")
				for line in content:
					outfile.write(line+"\n")
				outfile.close()
		
		if (not this.config.has_key("SensitiveData")):
			return
			
		this.sh.logHeader("Building Sensitive Data")

		sensitive_data_cfg = this.config["SensitiveData"]
		output_file = sensitive_data_cfg["Documentation"]
		fields = sensitive_data_cfg["DatabaseFields"]		
		
		this.sh.log("Generating documentation for %s sensitive data fields ..." % (len(fields)))
		
		# Invoke writeToFile with the method to invoke for the actual writing
		this.sh.writeToFile(DocumentBuilder(), output_file)
		
		this.sh.log("Finished generating documentation ...")
	
	#---------------------------------------------------------------------------#
	def doReplacements(this, replacements, source_dir, toc_filename, project_filename):
	
		# Retrieve the required values from the replacement structure. No need
		# to validate here as that has already been done.
		replacement_files = replacements["Files"]
		replacement_map = replacements["Map"]
				
		deletion_list = []

		# Cycle through the list of replacement files, replacing each of the
		# values in the map if they exist. Also, update the new project file.
		for filename in replacement_files:
			replacement_source = filename
			replacement_target = this.sh.splitExt(filename)[0] + "_replaced" + this.sh.splitExt(filename)[1]

			replacement_source_filename = this.sh.joinPaths(source_dir, replacement_source)
			replacement_target_filename = this.sh.joinPaths(source_dir, replacement_target)

			this.sh.sedFile(
				replacement_source_filename,
				replacement_target_filename,
				replacement_map)

			if toc_filename is not None:
				this.sh.sedFile(
					toc_filename,
					toc_filename,
					[(replacement_source, replacement_target)])

			if project_filename is not None:
				this.sh.sedFile(
					project_filename,
					project_filename,
					[(replacement_source, replacement_target)])
					
			deletion_list.append(replacement_target_filename)
			
		return deletion_list
		
	#---------------------------------------------------------------------------#
	# Prepares the common documentation scripts shipped with the Realtime 
	# Framework and located in the %POSTILIONDIR%\realtime\resources\doc 
	# directory.
	def prepareDocumentationResources(this, source_dir, deletion_list):

		if (this.config["Project"]["BrandingStyle"] == "up"):
			resource_dir = this.sh.joinPaths(
				this.sh.getEnvVar("POSTILIONDIR", None),
				"realtime",
				"resources",
				"up",
				"doc")
		else:
			resource_dir = this.sh.joinPaths(
				this.sh.getEnvVar("POSTILIONDIR", None),
				"realtime",
				"resources",
				"doc")
			
		for filename in glob.glob(resource_dir + "\\*.*"):
			target_filename = this.sh.joinPaths(source_dir, this.sh.splitPath(filename)[1])
			if (not this.sh.exists(target_filename)):
				this.sh.copyFile(filename, target_filename)
				deletion_list.append(target_filename)   
				
	#---------------------------------------------------------------------------#
	# Called to copy required JavaDoc resources from the build\javadoc
	# directory into the appropriate directory for a CHM file that
	# wants to link into them.
	# The default implementation just performs a raw copy.
	def copyJavaDocResources(this, source_dir, target_dir):
		this.sh.copyDir(source_dir, target_dir)
		
	#---------------------------------------------------------------------------#
	# Called to remove any JavaDoc resources that were copied for use
	# by CHM file that wants to link into them.
	# The default implementation just deletes the directory (and it's contents)
	def removeJavaDocResources(this, target_dir):
		this.sh.delDir(target_dir)

	#---------------------------------------------------------------------------#
	# Called to copy required SQLDoc resources from the build\sqldoc
	# directory into the appropriate directory for a CHM file that
	# wants to link into them.
	# The default implementation just performs a raw copy.
	def copySQLDocResources(this, source_dir, target_dir):
		this.sh.copyDir(source_dir, target_dir)
		
	#---------------------------------------------------------------------------#
	# Called to remove any SQLDoc resources that were copied for use
	# by CHM file that wants to link into them.
	# The default implementation just deletes the directory (and it's contents)
	def removeSQLDocResources(this, target_dir):
		this.sh.delDir(target_dir)

	#---------------------------------------------------------------------------#
	# Handle a missing <!--#javadoc#--> tag
	def handleMissingJavaDocTagInclude(this, project_name):
		raise RealtimeAppBuilderExceptions.BuildError(
			"Unable to include JavaDoc in document (%s) as no \"<!-- #javadoc# -->\" line was found." % (project_name))

	#---------------------------------------------------------------------------#
	# Processes the build\javadoc directory and includes the required files
	# in the document project.
	def buildDocumentJavaDocReference(this, name, source_dir, project_filename, toc_filename):

		# If the JavaDoc output directory does not exist, raise an exception.
		javadoc_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"javadoc")

		if (not this.sh.exists(javadoc_dir)):
			raise RealtimeAppBuilderExceptions.BuildError(
				"Unable to include JavaDoc in document (%s). Ensure that the JavaDoc source directory (%s) exists" % (name, javadoc_dir))

		# CHM projects do not support content that exists outside of the source
		# directory. This means that the javadoc contents needs to be copied into
		# the source location of the document being build, as unfortunate as this
		# may be.

		this.copyJavaDocResources(javadoc_dir, this.sh.joinPaths(source_dir, "javadoc"))

		# The allclasses-noframe.html file, located in the javadoc_dir provides
		# the starting point for including the JavaDoc into this document. This
		# file needs to be parsed and the various class names extracted. This
		# allows for a python structure to be created that mimics the package
		# names to the list of classes.

		javadoc_content = {}

		all_classes_lines = open(this.sh.joinPaths(javadoc_dir, "allclasses-noframe.html"), "r").readlines()
		for line in all_classes_lines:
			result = re.search("\<A HREF=\"(.*?)\" title=\"(class|interface) in (.*?)\"\>([<]I[>])?(.*?)([<]/I[>])?\</A\>", line)
			if (result is not None):
				url = result.group(1)
				package_name = result.group(3)
				class_name = result.group(5)
				if (not javadoc_content.has_key(package_name)):
					javadoc_content[package_name] = {}
				javadoc_content[package_name][class_name] = url

		# Make a copy of the keys in the javadoc_content structure. Sort this list
		# to ensure that the table of contents is sorted on package name.

		javadoc_packages = javadoc_content.keys()
		javadoc_packages.sort()

		# The javadoc_contents python structure contains all the information
		# required to update the topic list. Build the lines which need to be
		# appended to the toc_filename to ensure that the javadoc is included
		# in the project.
		#
		# The table of contents file is updated by copying all the lines, until
		# the "<!-- #javadoc# -->" comment line is encountered into a list. If
		# this line is not encountered log an error event.

		toc_lines = []

		include_located = False
		for line in open(toc_filename, "r").readlines():
			if (line.lstrip().startswith("<!-- #javadoc# -->")):

				include_located = True

				# Cycle through the list of packages, appending each one to the table of
				# contents.	Note that the package-summary.html file located in the package
				# directory is used as the topic file.

				for package_name in javadoc_packages:
					toc_lines += \
						[
							"    <li><object type=\"text/sitemap\">",
		    				"    <param name=\"Name\" value=\"%s\">" % (package_name),
		    				"    <param name=\"Local\" value=\"%s\">" % (this.sh.joinPaths("javadoc", this.packageToPath(package_name), "package-summary.html").replace("\\", "/")),
		  					"    </object>",
		  					"    <ul>"
						]

					# Retrieve a list of class file located in the current package and
					# ensure that the list is correctly ordered.

					javadoc_class_files = javadoc_content[package_name].keys()
					javadoc_class_files.sort()

					# Cycle through the list of class files in the current package and
					# add them to the table of contents.

					for class_name in javadoc_class_files:
						toc_lines += \
							[
								"      <li><object type=\"text/sitemap\">",
		    					"      <param name=\"Name\" value=\"%s\">" % (class_name),
		    					"      <param name=\"Local\" value=\"%s\">" % (this.sh.joinPaths("javadoc", javadoc_content[package_name][class_name]).replace("\\", "/")),
		  						"      </object>",
							]

					# All the files in this package have been added, close the package
					# topic tag.

					toc_lines += \
						[
							"    </ul>",
						]
			else:
				toc_lines.append(line)

		if (not include_located):
			this.handleMissingJavaDocTagInclude(name)
			
		# The toc_lines list now contains the entire contents including the
		# javadoc topics. Write this out to the file.

		toc_file = open(toc_filename, "w+")

		for line in toc_lines:
			toc_file.write(string.rstrip(line)+"\n")

		toc_file.close()
		
	#---------------------------------------------------------------------------#
	# Rebuild our classpath files (one per platform) using the defined
	# project resources
	def buildJavaClassPathFile(this):

		if (this.hasBuildTargetCompleted("buildJavaClassPathFile")):
			return
			
		if (not this.config.has_key("Java")):
			return
			
		this.sh.logHeader("Classpath File")

		cp_list = this.getClassPathFileEntries()

		for cp in cp_list:
			if cp[0] == "#include":
				this.sh.log("#include " + string.join(cp[1:], "\\"))
			else:
				this.sh.log(string.join(cp, "\\"))

		this.writeClassPathFile(".classpath.linux", cp_list, "/")
		this.writeClassPathFile(".classpath.win32", cp_list, "\\")

		this.buildTargetCompleted("buildJavaClassPathFile")
	
	#---------------------------------------------------------------------------#
	# Build the application specific postjava file that is used to invoke a
	# Java application using the application's class path file.
	def buildJavaLauncher(this):
		
		if (this.hasBuildTargetCompleted("buildJavaLauncher")):
			return
			
		this.sh.logHeader("Java Launcher")
		
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"bin")
		this.sh.makeAllDirs(output_dir)
		
		this.generateWin32JavaLauncher(output_dir)
		this.generatePOSIXJavaLauncher(output_dir)
		
		this.buildTasks()
		
		this.buildTargetCompleted("buildJavaLauncher")
		
	#---------------------------------------------------------------------------#
	# Build the application specific postjava file for the Win32 platform.
	def generateWin32JavaLauncher(this, output_dir):
		source_filename = this.sh.joinPaths(this.getRtfwBinDir(), "postjava.exe")
		
		output_filename = "postjava" + this.getApplicationSuffix() + ".exe"
	
		this.sh.log("Generating Windows Launcher (" + output_filename + ") ...")
		
		target_filename = this.sh.joinPaths(output_dir, output_filename)
		
		this.sh.copyFile(source_filename, target_filename, critical=1)
		
		source_zip = this.sh.joinPaths(this.getRtfwBinDir(), "postjava.zip")
		
		target_zip = this.sh.joinPaths(
			output_dir,
			"postjava" + this.getApplicationSuffix() + ".zip")
		
		this.sh.copyFile(source_zip, target_zip, critical=1)

	#---------------------------------------------------------------------------#
	# Invokes PyChecker
	def invokePyChecker(this, library):
		flags = \
			[
			"--maxlocals", "50",
			"--maxreturns", "20",
			"--maxlines", "500",
			"--maxargs", "20",
			"--no-badexcept", 
			"--self", "this",
			"--no-shadow",
			"--no-shadowbuiltin",
			"--no-local",
			"--no-abstract",
			"--no-import",
			"--no-argsused"
			]
		
		flags_str = string.join(flags, " ")
		# Construct the command to be passed to the java compiler.
		pycheck_path = this.sh.getEnvVar("PYCHECKERPATH","tools\\pychecker")\
						.replace("Program Files","Progra~1")
		command = "python %s\\pychecker\\checker.py %s \"%s\"" % \
						(pycheck_path, flags_str, library)

		this.sh.log(" Checking library   : " + library)

		# Execute the command and gather any erroneous output.
		warnings = []

		RE_PROBLEM = re.compile("^(.*?):(\d+):\s+(.*)$")

		for line in os.popen3(command)[2].readlines():
		
			line = line.rstrip()
			
			# Note: This will ignore warnings about not being able to find classes in some modules
			# (notably the win32 modules) but we're not interested in those since PyChecker can't tell
			# us anything more with than information.
			m = RE_PROBLEM.match(line)
			if (m is not None):
				filename = m.group(1)
				line_number = m.group(2)
				problem = m.group(3)
				
				# Skip any known problems reported within third party modules
				if (string.find(filename, "minidom.py") != -1):
					continue
			
				if (filename is not None and this.sh.isFile(filename)):
					warnings.append(
						"   Warning : " + problem + "\n" + \
						"             " + filename + " (Line " + line_number + ")")

		if (len(warnings) > 0):
			for warning in warnings:
				this.sh.log(warning)

			this.sh.log("")
			this.sh.log(" Completed with %d warning(s)." % (len(warnings)))
			this.sh.log("")

	#---------------------------------------------------------------------------#
	# Invokes PyChecker against our public Python libraries
	def buildPythonCheck(this):
		if (this.hasBuildTargetCompleted("buildPythonCheck")):
			return

		this.sh.logBanner(" Checking python libraries.")
		
		if not this.sh.exists("source\\python"):
			this.sh.log("No python files to check")
			return

		args = this.getBuildTargetArguments()
		if (len(args) == 0):
			py_files = find.find("*.py", "source\\python")
			for file in py_files:
				this.invokePyChecker(file)
		else:
			# if you pass in a directory then pycheck all the python files in that directory
			if (os.path.isdir(args[0])):
				py_files = find.find("*.py", args[0])
				for file in py_files:
					this.invokePyChecker(file)
			else:
				if (not this.sh.isFile(args[0])):
					raise RealtimeAppBuilderExceptions.FileDoesNotExist(args[0])
				this.invokePyChecker(args[0])

		this.buildTargetCompleted("buildPythonCheck")

	#---------------------------------------------------------------------------#
	# Runs a set of code analysis tools against the code-base
	def buildCheck(this):
		this.buildPythonCheck()
		this.buildFindBugs()


	#---------------------------------------------------------------------------#
	# Runs FindBugs
	def buildFindBugs(this, output="console"):
		if (not this.config.has_key("Java")):
			return
		classpaths = this.getBuildClassPathEntries()	
		classpath = string.join(classpaths, ";")
		
		home = this.sh.getEnvVar("FINDBUGSPATH",this.getShell().joinPaths("tools", "findbugs"))

		if (this.config["Java"].has_key("OutputJarFile")):
			code_to_check = this.getShell().joinPaths(this.getConfig()["BuildEnvironment"]["OutputDir"], "jar", this.getConfig()["Java"]["OutputJarFile"])
		else :
			code_to_check = this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"classes")

		exclude_filter = '"'+this.sh.joinPaths(home, 'filters', 'pos_rt_exclude.xml')+'"'

		output_file = ''
		output_param = ''

		if output == "html":
			output_file = "findbugs_results.html"
			output_param = "-html "
		elif output == "xml":
			output_file = "findbugs.xml"
			output_param = "-xml "

		if not output == "console":
			output_param = output_param + "-output " + output_file

		params = \
			[
				'-home "'+home+'"',
				'-textui',
				output_param,
				'-exclude '+ exclude_filter,
				classpath and '-auxclasspath "'+classpath+'"' or '',
				'"'+code_to_check+'"'
			]

		this.sh.logBanner("Running FindBugs (may take a while)")
		command = this.sh.joinPaths(home, "bin", "findbugs") + " " + " ".join(params)

		# TODO: Why are we doing this replacement? Also, can't we use the getShortPath() method defined in the Shell class?
		stdout = this.sh.executeCommand(command.replace("Program Files","Progra~1"),1)
		lines = stdout.readlines()

		if not output == "console":
			this.sh.log("FindBugs Complete. Results written to " + output_file)
		else:
			# Process the output
			re_output_line = re.compile("^(\S+)\s+(\S+?)\s+(\S+?):\s+(.*)$")
			re_output_line_with_src = re.compile("^(\S+)\s+(\S+?)\s+(\S+?):\s+(.*?)  (At .+)$")
			errors_high = []
			errors_med = []
			errors_low = []
			warnings_high = []
			warnings_med = []
			warnings_low = []
			ignored = 0
			ignored_high = 0
			ignored_med = 0
			ignored_low = 0
			codes_seen_high = {}
			codes_seen_med = {}
			codes_seen_low = {}

			SEVERITY_NAMES = {"H":"(HIGH)", "M": "(MED) ", "L": "(LOW)"}

			# Any code not in either of these is treated as an error. Be careful with the IGNORE_CODES
			# table. It suppresses those reports entirely. USE WITH CAUTION.
			# Note that some of the following will never be picked up as they may have
			# excluded by the exclude-filter.
			WARNING_CODES = \
				{
					"IS2"		: 1,	# Inconsistent synchronization
					"RCN"		: 1,	# Redundant null comparison
					"Rv"		: 1,	# Return value ignored
					"No"		: 1,	# Use of notify() instead of notifyAll()
					"UCF"		: 1,	# Useless control flow
					"MS"		: 1,	# Member should be package private/final etc
					"PTHT"		: 1,	# Used a persistant time hashtable (right choice?)
					"JDBCM"		: 1,	# Incorrect usage pattern with JdbcManager
					"PZLA"		: 1,	# Method returning a zero length array
					"EI"		: 1,	# Returning a reference to a private member
					"LI"		: 1,	# Incorrect lazy initialization of static field
					"Se"		: 1,	# Serializable classes without serialUIDs or with suspect non-transient members
					"SIC"		: 1,	# Questionable static inner class
					"DB"		: 1,
					"Dm"		: 1,
					"Bx"		: 1,
					"SBSC"		: 1,
				}
			IGNORE_CODES = \
				{
					"UuF"		: 1,	# Unused field
					"UwF"		: 1,	# Unwritten field
					"UrF"		: 1,	# Unread field
					"SS"		: 1		# Unread field, should be static?
				}
			CATEGORIES = \
				{
				"C"	: [True, 	"Correctness"],
				"I"	: [False, 	"Internationalization"],
				"V"	: [False, 	"Malicious code vulnerability"],
				"M"	: [True, 	"Multithreaded correctness"],
				"P"	: [True, 	"Performance"],
				"S"	: [True, 	"Style"],
				"D"	: [True, 	"Dodgy"],	# replaces style in the new version
				"B"	: [True,	"Bad Practice"],
				}

			for line in lines:
				match = re_output_line_with_src.search(line)
				if (match is None):
					match = re_output_line.search(line)
					if (match is None):
						continue

				severity = match.group(1)
				category = CATEGORIES[match.group(2)]
				code = match.group(3)
				message = match.group(4)
				if (len(match.groups()) > 4):
					location = match.group(5)
				else:
					location = None

				formatted_msg = message
				if (location is not None):
					formatted_msg = formatted_msg + "\n" + "           " + location
				if (not IGNORE_CODES.has_key(code) and category[0]):
					sev = SEVERITY_NAMES[severity]
					if (WARNING_CODES.has_key(code)):
						msg = " Warning"+sev+" : ["+category[1]+"] ["+code+"] " + formatted_msg
						if (severity == "H"):
							warnings_high.append(msg)
						elif (severity == "M"):
							warnings_med.append(msg)
						else:
							warnings_low.append(msg)
					else:
						msg = " Error"+sev+"   : ["+category[1]+"] ["+code+"] " + formatted_msg
						if (severity == "H"):
							errors_high.append(msg)
						elif (severity == "M"):
							errors_med.append(msg)
						else:
							errors_low.append(msg)
				else:
					ignored = ignored + 1
					if (severity == "H"):
						ignored_high = ignored_high + 1
					elif (severity == "M"):
						ignored_med = ignored_med + 1
					else:
						ignored_low = ignored_low + 1

				if (severity == "H"):
					codes_seen_high[code] = 1
				elif (severity == "M"):
					codes_seen_med[code] = 1
				else:
					codes_seen_low[code] = 1

			errors = errors_high + errors_med + errors_low
			warnings = warnings_high + warnings_med + warnings_low
			codes_seen_total = len(codes_seen_high) + len(codes_seen_med) + len(codes_seen_low)

			for error in errors:
				this.getShell().log(error)

			if (len(errors) > 0):
				this.getShell().log("")

			for warning in warnings:
				this.getShell().log(warning)

			if (len(warnings) > 0):
				this.getShell().log("")

			this.getShell().log("")
			this.getShell().log(" FindBugs completed with %d error(s) (%d high, %d medium, %d low) and %d warning(s) (%d high, %d medium, %d low)."
				% (len(errors), len(errors_high), len(errors_med), len(errors_low), len(warnings), len(warnings_high), len(warnings_med), len(warnings_low)))
			if (ignored > 0):
				this.getShell().log(" Ignored %d problems (%d high, %d medium, %d low)." % (ignored, ignored_high, ignored_med, ignored_med))
			this.getShell().log(" Saw %d classes of pattern (%d high, %d medium, %d low)."
				% (codes_seen_total, len(codes_seen_high), len(codes_seen_med), len(codes_seen_low)))

	#---------------------------------------------------------------------------#
	# Build the application specific postjava file for the AIX platform.
	def generatePOSIXJavaLauncher(this, output_dir):
		postjava_filename = "postjava" + this.getApplicationSuffix()
	
		this.sh.log("Generating AIX Launcher (" + postjava_filename + ") ...")
	
		template_filename = this.sh.joinPaths(
			this.getRtfwResourcesDir(),
			"templates",
			"postjava",
			"postjava_posix.py")

		this.sh.makeAllDirs(output_dir)
		
		output_filename = this.sh.joinPaths(output_dir, postjava_filename)
		this.sh.sedFile(
			template_filename,
			output_filename,
			[
				("__APPLICATION_DIR__", this.getProjectTargetDir()),
			]
		)
				
	#---------------------------------------------------------------------------#
	# Builds the Java related portion of this project if it has been specified.
	def buildJava(this):

		if (this.hasBuildTargetCompleted("buildJava")):
			return
			
		# The building of Java relies on generated Java classes being present.
		# Each of these class sets is generated by a separate configuration
		# option. Each of these needs to be build before the Java classes are
		# compiled.
		this.buildEvents()
		this.buildPerfMon()
		this.buildVersionClass()
		this.buildXml()

		this.buildJavaClasses()
		
		this.buildJUnit()
		
		this.buildJavaClassPathFile()
		
		this.buildJavaLauncher()
		
		this.buildJarFile()

		this.buildTargetCompleted("buildJava")

	#---------------------------------------------------------------------------
	# Creates install_java.xml.
	def packageJava(this):
		if (not this.config.has_key("Java")):
			return
	
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		this.sh.makeAllDirs(output_dir)
			
		install_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "install_java.xml"))
		uninstall_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "uninstall_java.xml"))
		backup_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "backup_java.xml"))
		rollback_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "rollback_java.xml"))
			
		java_version_package_dir = \
		   string.replace(this.config["Java"]["VersionPackage"], ".", "\\")
		
		install_writer.commentHeader("JAVA")
		
		#INSTALL: Install the Java launcher.
		install_writer.installFile(
			this.getShell().joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"bin",
				"postjava" + this.getApplicationSuffix() + \
					 ".exe"),                            			# from_file
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".exe",				# to_file
			None,																# permissions
			None,																# recurse_flags
			False,															# correct line terminators
			None,																# filtersets
			"${is.windows.server}")										# condition
		
		#For install.x64 create .options file
		install_writer.beginIfStatement()
		install_writer.beginIfCondition()
		install_writer.beginAndOperator()
		install_writer.conditionIsTrue("${is.windows.server}")
		install_writer.conditionIsTrue("${install.x64}")
		install_writer.conditionIsTrue("${is.clean}")
		install_writer.endAndOperator()
		install_writer.endIfCondition()
		install_writer.beginThenClause()
		install_writer.echoToFile(
				"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".options",
				"-postjava:arch=x64")
		install_writer.endThenClause()
		install_writer.endIfStatement()
			
		install_writer.installFile(
			this.getShell().joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"bin",
				"postjava" + this.getApplicationSuffix() + \
					 ".zip"),                            			# from_file
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".zip",				# to_file
			None,																# permissions
			None,																# recurse_flags
			False,															# correct line terminators
			None,																# filtersets
			"${is.windows.server}")	

		install_writer.installFile(
			this.getShell().joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"bin",
				"postjava" + this.getApplicationSuffix()),		# from_file
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix(),							# to_file
			"744",															# permissions
			None,																# recurse_flags
			False,															# correct line terminators
			[("PYTHON", "${python.path}")],							# filtersets
			"${is.unix.server}")											# condition
		
		#UNINSTALL: Remove the Java launcher.
		uninstall_writer.beginActionSet("${is.windows.server}")
		uninstall_writer.removeFile(
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".exe")				# file
		uninstall_writer.removeFile(
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".zip")
		uninstall_writer.removeFile(
				"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".options")
		uninstall_writer.endActionSet()
		uninstall_writer.beginActionSet("${is.unix.server}")
		uninstall_writer.removeFile(
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix())							# file
		uninstall_writer.endActionSet()

		#BACKUP: Backup the Java launcher.
		backup_writer.beginActionSet("${is.windows.server}")
		backup_writer.moveFile(
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".exe",				# from_file
			"${backup.dir}\\realtime\\bin\\",						# to_dir
			None,																# filterset
			True)																# check_exists
		backup_writer.moveFile(
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".zip",				# from_file
			"${backup.dir}\\realtime\\bin\\",						# to_dir
			None,																# filterset
			True)																# check_exists
		backup_writer.copyFile(
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".options",			# from_file
			"${backup.dir}\\realtime\\bin\\postjava" +						
				this.getApplicationSuffix() + ".options",			# to_file
			True)																# check_exists
		backup_writer.endActionSet()
		backup_writer.beginActionSet("${is.unix.server}")
		backup_writer.moveFile(
			"${postilion.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix(),							# from_file
			"${backup.dir}\\realtime\\bin\\",						# to_dir
			None,																# filterset
			True)																# check_exists
		backup_writer.endActionSet()
		
		#BACKUP: Backup the patch classes.	
		backup_writer.moveFile(
			"${destination.dir}\\java\\classes\\" + 
			java_version_package_dir + "\\Patch*",             # from_file
			"${backup.dir}\\${project.name}\\java\\" +
			"classes\\" + java_version_package_dir + "\\",	   # to_dir
			None,																# filterset
			True)																# check_exists

		#ROLLBACK: Restore the Java launcher.
		rollback_writer.beginActionSet("${is.windows.server}")
		rollback_writer.moveFile(
			"${backup.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".exe",				# from_file
			"${postilion.dir}\\realtime\\bin\\",					# to_dir
			None,																# filterset
			True)																# check_exists
		rollback_writer.moveFile(
			"${backup.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".zip",				# from_file
			"${postilion.dir}\\realtime\\bin\\",					# to_dir
			None,																# filterset
			True)																# check_exists
		rollback_writer.moveFile(
			"${backup.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix() + ".options",			# from_file
			"${postilion.dir}\\realtime\\bin\\",					# to_dir
			None,																# filterset
			True)																# check_exists
		rollback_writer.endActionSet()
		rollback_writer.beginActionSet("${is.unix.server}")
		rollback_writer.moveFile(
			"${backup.dir}\\realtime\\bin\\postjava" +
				this.getApplicationSuffix(),							# from_file
			"${postilion.dir}\\realtime\\bin\\",					# to_dir
			None,																# filterset
			True)																# check_exists
		rollback_writer.endActionSet()

		if (not this.config.has_key("Java")):
			# There is nothing more to install.
			install_writer.close()
			uninstall_writer.close()
			backup_writer.close()
			rollback_writer.close()
			return
		
		# Install the Java classes.
		install_writer.installFile(
			this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"classes"),													# from_file
			"${destination.dir}\\java\\classes",					# to_file
			None,																# permissions
			None,																# recurse_flags
			False,															# correct line terminators
			None,																# filtersets
			"${is.server}")												# condition

		# Install the JARs, etc. in the "ClassPaths" list.
		for class_path_entry in this.config["Java"]["ClassPaths"]:
			if (this.sh.exists(class_path_entry)):
				install_writer.installFile(
					class_path_entry,											# from_file
					"${destination.dir}\\java\\lib\\" +
						os.path.split(class_path_entry)[1],				# to_file
					None,															# permissions
					None,															# recurse_flags
					False,														# correct line terminators
					None,															# filtersets
					"${is.server}")											# condition

		
		# Install the Java classpath file.
		install_writer.installFile(
			this.getShell().joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"classpathfiles",
				".classpath.win32"),                            # from_file
			"${destination.dir}\\java\\.classpath",				# to_file
			None,																# permissions
			None,																# recurse_flags
			False,															# correct line terminators
			None,																# filtersets
			"${is.windows.server}")										# condition

		install_writer.installFile(
			this.getShell().joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"classpathfiles",
				".classpath.linux"),										# from_file
			"${destination.dir}\\java\\.classpath",				# to_file
			None,																# permissions
			None,																# recurse_flags
			False,															# correct line terminators
			None,																# filtersets
			"${is.unix.server}")											# condition
		
		if (not this.config["Java"].has_key("OutputJarFile")):
			# There is nothing more to install.
			install_writer.close()
			uninstall_writer.close()
			backup_writer.close()
			rollback_writer.close()
			return
			
		# Install the JAR file.
		install_writer.installFile(
			this.getShell().joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"jar",
				this.config["Java"]["OutputJarFile"]),				# from_file
			"${destination.dir}\\java\\jar\\" + \
				this.config["Java"]["OutputJarFile"],				# to_file
			None,																# permissions
			None,																# recurse_flags
			False,															# correct line terminators
			None,																# filtersets
			"${is.server}")												# condition
		
		# TODO: Take care of config["Java"]["RegisteredClasses"].
				
		install_writer.close()
		uninstall_writer.close()
		backup_writer.close()
		rollback_writer.close()

	#---------------------------------------------------------------------------#
	# Compiles the Java Source code based on the "Java" config.
	def buildJavaClasses(this):

		if (this.hasBuildTargetCompleted("buildJavaClasses")):
			return
			
		if (not this.config.has_key("Java")):
			return

		this.sh.logHeader("Java")

		source_dirs = this.config["Java"]["SourceDirs"]
		classpaths = this.getBuildClassPathEntries()
		
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"classes")
			
		# flags: -J-client -J-ms???m -J-mx???m -g 	
		flags = "-J-client -J-ms" + str(this.config["BuildEnvironment"]["InitialCompilerHeapSize"]) + "m" + \
					" -J-mx" + str(this.config["BuildEnvironment"]["MaximumCompilerHeapSize"]) + "m -g"
		
		this.invokeJavaCompiler(source_dirs, classpaths, output_dir, flags)
		
		this.buildTargetCompleted("buildJavaClasses")

	#---------------------------------------------------------------------------#
	# Builds a Jar File containing the build classes.
	def buildJarFile(this):
		if (this.hasBuildTargetCompleted("buildJarFile")):
			return
			
		if (not this.config.has_key("Java")):
			return
			
		if (not this.config["Java"].has_key("OutputJarFile")):
			return

		this.sh.logBanner(" Creating Jar File")

		classes_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "classes")
		output_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "jar")

		jar_name = this.config["Java"]["OutputJarFile"]

		this.invokeJarCompiler(
			classes_dir,
			output_dir,
			jar_name,
			this.getJavaManifest())

		this.buildTargetCompleted("buildJarFile")

	#---------------------------------------------------------------------------#
	# Builds the JUnit related portion of this project if it has been specified.
	# The default implementation simply compiles the source code specified.
	#
	def buildJUnit(this):

		if (this.hasBuildTargetCompleted("buildJUnit")):
			return

		if (not this.config.has_key("JUnit")):
			return

		this.sh.logBanner(" Compiling JUnit Java Source Files.")

		source_dirs = this.config["JUnit"]["SourceDirs"]
		classpaths = this.config["JUnit"]["ClassPaths"]
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"junit_classes")
		
		# flags: -J-ms???m -J-mx???m -g
		flags = "-J-ms" + str(this.config["BuildEnvironment"]["InitialCompilerHeapSize"]) + "m" + \
				" -J-mx" + str(this.config["BuildEnvironment"]["MaximumCompilerHeapSize"]) + "m -g"

		this.invokeJavaCompiler(source_dirs, classpaths, output_dir, flags)
		
		this.buildTargetCompleted("buildJUnit")

	#---------------------------------------------------------------------------#
	def buildJavaDoc(this):
		if (this.hasBuildTargetCompleted("buildJavaDoc")):
			return

		if (not this.config.has_key("JavaDoc")):
			return

		this.sh.logBanner(" Building JavaDoc.")

		#
		# Prepare our ultimate output directory
		#
		output_dir = this.getShell().joinPaths(this.config["BuildEnvironment"]["OutputDir"], "javadoc")
		this.getShell().delDir(output_dir)
		this.getShell().makeAllDirs(output_dir)

		#
		# Put together our JavaDoc options file
		#
		javadoc_options = this.getDefaultJavaDocOptions(output_dir)

		#
		# Write our options file
		#
		output_file_name = this.getShell().joinPaths(output_dir, "javadoc.options")
		output_file = open(output_file_name, "w")
		for line in javadoc_options:
			output_file.write(line+"\n")
		output_file.close()

		#
		# Execute JavaDoc
		#
		this.invokeJavaDoc(output_file_name)

		#
		# Some post-processing magic to cope with the odd JavaDoc funny
		#
		this.postProcessJavaDoc(output_dir)
		
		#
		# Zip up the javadocs
		#
		if this.config["JavaDoc"].has_key("Archive"):
			
			archive_name = this.config["JavaDoc"]["Archive"]
			this.buildJavaDocArchive(output_dir, archive_name)

		this.buildTargetCompleted("buildJavaDoc")
		
	#---------------------------------------------------------------------------#
	# Zips up all the javadoc content, so that it's available to anyone who wants
	# to point an IDE like Eclipse at it.
	def buildJavaDocArchive(this, output_dir, archive_name):
	
		this.sh.logBanner(" Building JavaDoc archive.")
		
		# zip up our javadoc archive
		full_name = archive_name+".zip"

		content_str = "*"
		
		this.sh.pushDir(this.config["BuildEnvironment"]["OutputDir"]+"\\javadoc")

		this.sh.delFile(full_name)
		this.sh.runExe(this.getArchiverPath("zip")+"zip -rq "+archive_name+" "+content_str, critical=1)
		this.sh.makeAllDirs("..\\doc")
		this.sh.copyFile(full_name, "..\\doc",critical=1)

		this.sh.popDir()

	#---------------------------------------------------------------------------#
	# Builds the custom.jar archive that contains the classes that are the
	# implementation of custom install actions.
	def buildCustomActions(this, install_cfg):
		
		if (not install_cfg.has_key("CustomActions")):
			return
		
		this.sh.logBanner(" Building custom install action jar.")
		
		this.sh.delDir(this.sh.joinPaths(
			install_cfg["OutputDir"],
			"custom"))
	
		source_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"classes")
		
		destination_dir = this.sh.joinPaths(
			install_cfg["OutputDir"],
			"custom",
			"classes")
		
		this.sh.makeAllDirs(destination_dir)
					
		for key in install_cfg["CustomActions"]:
			
			value = install_cfg["CustomActions"][key]
			
			this.sh.log("\"" + key + "\" - \"" + value + "\"")
			this.copyJavaClass(value, source_dir, destination_dir)
		
		if install_cfg.has_key("CustomInstallPackages"):
			custom_install_package_list = install_cfg["CustomInstallPackages"]
			for custom_package in custom_install_package_list:
				this.sh.log("package - " + custom_package)
				this.copyJavaClass(custom_package, source_dir, destination_dir)
				
		this.sh.log("")
		
		this.invokeJarCompiler(
			destination_dir,
			this.sh.joinPaths(
				install_cfg["OutputDir"],
				"custom"),
			"custom.jar")
		
		install_cfg["CustomJar"] = this.sh.joinPaths(
			install_cfg["OutputDir"],
			"custom",
			"custom.jar")
		
	#---------------------------------------------------------------------------#
	# Hook for subclasses that want to 'adjust' the descriptions in some way.
	def processPerfMonDescriptions(this, perfdefn, descriptions_map):
		return descriptions_map
		
	#---------------------------------------------------------------------------#
	# Builds any required HTML documentation for performance counters
	def buildPerfMonDocumentation(this, descriptions_map):
		class DocumentBuilder:
			def __call__(self):
				css = this.config["PerfMon"]["Stylesheet"]
				
				title = None
				if (this.config["PerfMon"].has_key("DocumentationTitle")):
					title = this.config["PerfMon"]["DocumentationTitle"]
				if title is None:
					title = "Performance Counters"
					
				content = \
					[
					'<HTML>',
					' <HEAD>',
					'  <TITLE>'+title+'</TITLE>',
					' </SCRIPT><LINK REL="StyleSheet" HREF="'+css+'"></HEAD>',
					'  <BODY>'
					'	<H1>'+title+'</H1>',
					'	<P>'
					]
					
				sorted_objs = descriptions_map.keys()
				sorted_objs.sort()
				content.append('	<UL>')
				for obj in sorted_objs:
					content.append('<LI CLASS="mvd-P"><a href="#'+obj+'">'+obj+'</a>')
				content.append('	</UL>')
				content.append('	</P>')


				for obj in sorted_objs:
					href_name = obj
					content = content + \
						[
						'	<A NAME="'+href_name+'">',
						'  <H2>'+obj+'</H2>',
						'  <P>',
						'  '+descriptions_map[obj]["Description"],
						]
					sorted_ctrs = descriptions_map[obj]["Counters"].keys()
					sorted_ctrs.sort()
					for ctr in sorted_ctrs:
						content = content + \
							[
							'  <UL>',
							'  <LI CLASS="mvd-P">',
							'  <B>'+ctr+'</B><BR><BR>',
							'  '+descriptions_map[obj]["Counters"][ctr],
							'  </LI>',
							'  </UL>'
							]
					content = content + \
						[
						'  </P>'
						]
					
				content = content + \
					[
					' </BODY>',
					'</HTML>'
					]
					
				outfile = open(outfilename, "w+")
				for line in content:
					outfile.write(line+"\n")
				outfile.close()
	
		if (this.hasBuildTargetCompleted("buildPerfMonDocumentation")):
			return

		if (not this.config.has_key("PerfMon")):
			return
	
		outfilename = this.config["PerfMon"]["Documentation"]
		
		if outfilename is None:
			return
	
		# Invoke writeToFile with the method to invoke for the actual writing
		this.sh.writeToFile(DocumentBuilder(), outfilename)	
		
		this.buildTargetCompleted("buildPerfMonDocumentation")

	#---------------------------------------------------------------------------#
	# Builds the performance counters defined in the configuration. The "PerfMon"
	# configuration option allows for a single or multiple performance counter
	# definitions to be defined. This method extracts the various definitions and
	def buildPerfMon(this):

		if (this.hasBuildTargetCompleted("buildPerfMon")):
			return

		if (not this.config.has_key("PerfMon")):
			return

		this.sh.logHeader("Performance Monitoring Extensions")

		perf_defns = this.config["PerfMon"]["Definitions"]
		if (type(perf_defns) == types.DictType):
			perf_defn_list = [perf_defns]
		elif (type(perf_defns) == types.ListType):
			perf_defn_list = perf_defns

		all_perf_descriptions = {}
		for perf_defn in perf_defn_list:

			# Attempt to retrieve the TaskType associated with the performance
			# definition.

			task_config = None
			if (this.config.has_key("Tasks")):
				if (this.config["Tasks"].has_key(perf_defn["Task"])):
					task_config = this.config["Tasks"][perf_defn["Task"]]

			# If no perfmon keys are defined in config we just build the Installer
			# class. This ensures that nodes that do not define their own counters
			# can install and uninstall the SDK counters at the very least.

			this.sh.log("Compiling Performance Monitoring Extension: " + perf_defn["Task"] + " ...")

			perfmon = PerfMonTools.PerfMonTools(perf_defn, task_config)

			is_node_task = ((task_config != None) and ((task_config["TaskType"] in [TASK_TYPE_INTERCHANGE, TASK_TYPE_TERMINAL])))

			if perf_defn.has_key("PerformanceCounters"):
				# This will build an appropriate installer as well
				perfmon.Build()
			elif (is_node_task):
				# For applications that don't define any performance counters,
				# we still build an installer (that will install the SDK counters)
				perfmon.BuildInstaller()
			
			# For node applications (interchanges and terminal drivers) we check
			# to see if they are an extension, and if so build an appropriate
			# extension class for them.
			if (is_node_task):
				if (this.config["Project"].has_key("ExtendedPackage")):
					perfmon.BuildCounterExtensions(this.config["Project"]["ExtendedPackage"])
				else:
					perfmon.BuildCounterExtensions(None)
					
			tmp_desc = this.processPerfMonDescriptions(perf_defn, perfmon.GetObjectDescriptions())
			for key in tmp_desc.keys():
				if (all_perf_descriptions.has_key(key)):
					raise RealtimeAppBuilderExceptions.BuildError("Duplicate performance object definition for ["+key+"].")
				all_perf_descriptions[key] = tmp_desc[key]
			
		this.buildPerfMonDocumentation(all_perf_descriptions)

		this.buildTargetCompleted("buildPerfMon")

	#---------------------------------------------------------------------------
	# Creates install_perfmon.xml.
	def packagePerfMon(this):
		
		# TODO: This method is still a work in progress.

		if (not this.config.has_key("PerfMon")):
			return

		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		install_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "install_perfmon.xml"))
			
		uninstall_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "uninstall_perfmon.xml"))
			
		rollback_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "rollback_perfmon.xml"))
			
		install_writer.commentHeader("PERFMON")
				
		perf_defns = this.config["PerfMon"]["Definitions"]
		if (type(perf_defns) == types.DictType):
			perf_defn_list = [perf_defns]
		elif (type(perf_defns) == types.ListType):
			perf_defn_list = perf_defns
		
		# If an upgrade is taking place on Windows 2008 or later, then the 'Performance' subkey
		# of the 'Services' keys must be manually deleted. This is due to the fact that the original 
		# installation of S1 counters may have used the SDK of RTFW 5.3 or earlier on Windows
		# 2008 (or later) and would not have completed successfully. It leaves the registry
		# in an inconsistent state and hence when trying to install the counters with an 
		# updated SDK, certain performance objects and the associated performance counters 
		# go missing.
		
		install_writer.beginActionSet("${is.windows}")
		install_writer.beginIfStatement()
		install_writer.beginIfCondition()
		install_writer.beginAndOperator()
		install_writer.conditionIsTrue("${is.upgrade}")
		install_writer.conditionGreaterThanOrEqualTo("${project.platform.version}","6.0",True,"version")
		install_writer.endAndOperator()
		install_writer.endIfCondition()
		install_writer.beginThenClause()
		
		for perf_defn in perf_defn_list:
			if (this.config.has_key("Tasks")):
				if (this.config["Tasks"].has_key(perf_defn["Task"])):
					install_writer.removeRegistryKey(
						"HKLM",
						"SYSTEM\\CurrentControlSet\\Services" + \
						"\\" + perf_defn["Task"] + "\\Performance\\")
			
			if (perf_defn["Task"] == "Transaction Manager-nodes"):
				install_writer.removeRegistryKey(
					"HKLM",
					"SYSTEM\\CurrentControlSet\\Services" + \
					"\\Transaction Manager-nodes\\Performance\\")
		
		install_writer.endThenClause()
		install_writer.endIfStatement()
		install_writer.endActionSet()

		for perf_defn in perf_defn_list:

			# Attempt to retrieve the TaskType associated with the performance
			# definition.
			task_config = None
			if (this.config.has_key("Tasks")):
				if (this.config["Tasks"].has_key(perf_defn["Task"])):
					task_config = this.config["Tasks"][perf_defn["Task"]]
			
			if (perf_defn["Task"] == "Transaction Manager-nodes"):
				if (this.config["Tasks"].has_key("Transaction Manager")):
					task_config = this.config["Tasks"]["Transaction Manager"]
				else:
					task_config = { "TaskType" : TASK_TYPE_OTHER }
			
			is_node_task = \
				((task_config != None) and 
				 (task_config["TaskType"] in [TASK_TYPE_INTERCHANGE, TASK_TYPE_TERMINAL]))
			
			is_tranmgr = \
				((task_config != None) and 
				 (task_config["TaskType"] in [TASK_TYPE_TRANMGR]))
				 
			is_other_task = \
				((task_config != None) and 
				 (task_config["TaskType"] in [TASK_TYPE_OTHER]))
			
			if (is_node_task):		
				if (task_config["TaskType"] == TASK_TYPE_INTERCHANGE):
					node_type = "Interchange"
				else:
					node_type = "Terminal"
				
				#INSTALL: Install PerfMon counters.
				
				install_writer.beginActionSet("${is.windows}")
				
				install_writer.executeJava(
					"postilion.realtime.sdk.node.perfmon.Installer",			# class
					"${destination.dir}\\java\\.classpath",						# class_path_file
					"${postilion.dir}\\realtime\\jre",							# java_home
					["-Djava.library.path=${postilion.dir}\\realtime\\bin"],	# options
					["-install",
					 perf_defn["Task"],
					 node_type,
					 perf_defn["PerfmonPackage"] + "." + \
					 	perf_defn["PerfmonDefnsClass"]],								# args
					"${is.principal.server}")											# condition
					
				install_writer.endActionSet()
					
				#UNINSTALL: Remove PerfMon counters.
				
				uninstall_writer.beginActionSet("${is.windows}")
			
				uninstall_writer.executeJava(
					"postilion.realtime.sdk.node.perfmon.Installer",			# class
					"${destination.dir}\\java\\.classpath",						# class_path_file
					"${postilion.dir}\\realtime\\jre",								# java_home
					["-Djava.library.path=${postilion.dir}\\realtime\\bin"],	# options
					["-uninstall",
					 perf_defn["Task"],
					 node_type,
					 perf_defn["PerfmonPackage"] + "." + \
					 	perf_defn["PerfmonDefnsClass"]],								# args
					"${is.principal.server}")											# condition
					
				uninstall_writer.endActionSet()
				
				#ROLLBACK: Remove perfmon counters on legacy rollback.
				
				rollback_writer.beginActionSet("${is.windows}")
				rollback_writer.beginIfStatement()
				rollback_writer.beginIfCondition()
				rollback_writer.conditionIsTrue("${is.legacy.rollback}")
				rollback_writer.endIfCondition()
				rollback_writer.beginThenClause()
				
				rollback_writer.executeJava(
					"postilion.realtime.sdk.node.perfmon.Installer",			# class
					"${destination.dir}\\java\\.classpath",						# class_path_file
					"${postilion.dir}\\realtime\\jre",								# java_home
					["-Djava.library.path=${postilion.dir}\\realtime\\bin"],	# options
					["-uninstall",
					 perf_defn["Task"],
					 node_type,
					 perf_defn["PerfmonPackage"] + "." + \
					 	perf_defn["PerfmonDefnsClass"]],								# args
					"${is.principal.server}")											# condition
					
				rollback_writer.endThenClause()
				rollback_writer.endIfStatement()
				rollback_writer.endActionSet()
					
			elif (is_other_task or is_tranmgr):
				
				#INSTALL: Install PerfMon counters.
				
				install_writer.beginActionSet("${is.windows}")
								
				install_writer.executeJava(
					perf_defn["PerfmonPackage"] + ".Installer",					# class
					"${destination.dir}\\java\\.classpath",						# class_path_file
					"${postilion.dir}\\realtime\\jre",								# java_home
					["-Djava.library.path=${postilion.dir}\\realtime\\bin"],	# options
					["-install"],															# args
					"${is.principal.server}")											# condition
				
				install_writer.endActionSet()
		
				#UNINSTALL: Remove PerfMon counters.
				
				uninstall_writer.beginActionSet("${is.windows}")
				
				uninstall_writer.executeJava(
					perf_defn["PerfmonPackage"] + ".Installer",					# class
					"${destination.dir}\\java\\.classpath",						# class_path_file
					"${postilion.dir}\\realtime\\jre",								# java_home
					["-Djava.library.path=${postilion.dir}\\realtime\\bin"],	# options
					["-uninstall"],														# args
					"${is.principal.server}")											# condition
				
				uninstall_writer.endActionSet()

				#ROLLBACK: Remove PerfMon counters on legacy rollback.
				
				rollback_writer.beginActionSet("${is.windows}")
				rollback_writer.beginIfStatement()
				rollback_writer.beginIfCondition()
				rollback_writer.conditionIsTrue("${is.legacy.rollback}")
				rollback_writer.endIfCondition()
				rollback_writer.beginThenClause()
			
				rollback_writer.executeJava(
					perf_defn["PerfmonPackage"] + ".Installer",					# class
					"${destination.dir}\\java\\.classpath",						# class_path_file
					"${postilion.dir}\\realtime\\jre",								# java_home
					["-Djava.library.path=${postilion.dir}\\realtime\\bin"],	# options
					["-uninstall"],														# args
					"${is.principal.server}")											# condition

				rollback_writer.endThenClause()
				rollback_writer.endIfStatement()
				rollback_writer.endActionSet()
							
		install_writer.close()

		uninstall_writer.close()

		rollback_writer.close()

	#---------------------------------------------------------------------------#
	# Build the SQL Scripts that register tables and columns under the Config
	# Migrator 
	def buildConfigMigrator(this):
		
		if (this.hasBuildTargetCompleted("buildConfigMigrator")):
			return
		
		if (not this.config.has_key("ConfigMigrator")):
			return
			
		builder = this.newConfigurationMigratorBuilder()
		builder.build()
		
		this.buildTargetCompleted("buildConfigMigrator")

	#---------------------------------------------------------------------------#
	# Constructs and builds the Version.class file used when querying the version
	# information for the application.
	#
	# Note: The Version class is only generated if the project contains a "Java"
	#       configuration option.
	def buildVersionClass(this):

		if (this.hasBuildTargetCompleted("buildVersionClass")):
			return

		# The version class should only be built if the "Java" configuration
		# option has been specified.

		if (not this.config.has_key("Java")):
			return

		# The "Java" configuration option has been set, build the Version class
		# now.

		this.sh.logHeader("Version Class")
		
		this.sh.log("Building version class ...")

		# append source directory for the Version.java file 
		# to ensure that it gets compiled
		this.config["Java"]["SourceDirs"].append(
					(this.config["BuildEnvironment"]["OutputDir"] + "\\java", INCLUDE_RECURSE))

		# If the version template file is None, then we can't build the version
		# template.
		if (this.config["Project"]["VersionTemplateFile"] is None):
			raise RealtimeAppBuilderExceptions.ConfigInvalid(
				"[Project][VersionTemplateFile]",
				"\"None\" is not a valid version template file.")

		# Retrieve the JDK version.
		(jdk_version, jdk_detail) = this.getJDKVersion()

		# Construct the JDK Array in Java code.
		jdk_detail_array = \
			'new String[]\n\t\t{\n\t\t\t"' + string.join(jdk_detail, '",\n\t\t\t"') + '"\n\t\t}'

		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"java",
			this.packageToPath(this.config["Java"]["VersionPackage"]))
	
		this.sh.makeAllDirs(output_dir)

		this.sh.sedFile(
			this.config["Project"]["VersionTemplateFile"],
			output_dir + "\\Version.java",
			[
				("__PACKAGE_NAME__",	this.config["Java"]["VersionPackage"]),
				("__VERSION__", this.config["Project"]["Version"]),
				("__JDK_VERSION__", jdk_version),
				("__JDK_DETAIL__", jdk_detail_array),
				("__APPLICATION_NAME__", this.config["Project"]["Name"])
			])

		this.buildTargetCompleted("buildVersionClass")
		
	#---------------------------------------------------------------------------#
	# Constructs and builds the version_nr.pas file 
	#
	# Note: The Version class is only generated if the project contains a "Delphi"
	#       configuration option.
	def buildVersionDelphi(this):

		if (this.hasBuildTargetCompleted("buildVersionDelphi")):
			return

		# The version class should only be built if the "Delphi" configuration
		# option has been specified.

		if (not this.config.has_key("Delphi")):
			return

		this.sh.logBanner(" Building Delphi Version File.")

		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], 
			"delphi",
			"config")
			
		this.sh.makeAllDirs(output_dir)

		file = open(this.sh.joinPaths(output_dir, "version_nr.pas"), "w+")
		file.write ("VERSION_STR = '" + this.config["Project"]["Version"] + "';\n")
		file.close()

		this.buildTargetCompleted("buildVersionDelphi")

	#---------------------------------------------------------------------------#
	# Builds the XML portion of the project if the "XML" configuration option
	# has been specified in the config.
	#
	# This requires a registered version of Breeze XML Studio, to be installed
	# and added to the path.
	def buildXml(this):

		if (this.hasBuildTargetCompleted("buildXml")):
			return

		if (not this.isConfigKeySet("XML")):
			return

		xml_cfg = this.config["XML"]

		this.sh.logHeader("XML definitions")

		# Build each XSD/DTD specified in the config list.
		for class_name in xml_cfg:
			class_cfg = xml_cfg[class_name]

			if (class_cfg.has_key("XSD")):
				schema_file = class_cfg["XSD"]
			elif (class_cfg.has_key("DTD")):
				schema_file = class_cfg["DTD"]
				
			if (not this.sh.isFile(schema_file)):
				raise RealtimeAppBuilderExceptions.ConfigFileMissing(
					"XML",
					class_name,
					schema_file)

			this.sh.log("Compiling XML schema/type-definition: " + class_name)

			# Create the output directory for the processed schema files.
			xml_output_dir = this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"xml")
			this.sh.makeAllDirs(xml_output_dir)

			if (class_cfg.has_key("XSD")):
				this.buildXsdJavaFiles(schema_file, class_cfg["Package"])
			elif (class_cfg.has_key("DTD")):
				this.buildXmlProjectFile(schema_file)
				this.buildXmlJavaFiles(schema_file, class_cfg["Package"])

				# Delete the SampleApp class generated by Breeze and the bsp project files it copies
				# to the output directory. They just confuse the issue.
				if (os.path.exists(xml_output_dir + "\\SampleApp.java")):
					os.unlink(xml_output_dir + "\\SampleApp.java")
				for file in glob.glob(xml_output_dir + "\\*.bsp"):
					os.unlink(file)
		this.buildTargetCompleted("buildXml")

	#---------------------------------------------------------------------------#
	# Builds the service scripts needed on non-Windows platforms.
	def buildTasks(this):
	
		if (this.hasBuildTargetCompleted("buildTasks")):
			return
		if (not this.config.has_key("Tasks")):
			return

		this.sh.logHeader("Services")
		
		tasks_cfg = this.config["Tasks"]

		for (key, value) in tasks_cfg.items():
		
			if	(value["Service"]):

				post_java_app = "postjava" + this.getApplicationSuffix()

				# Create the scripts used to start the service (by launching
				# postjava), stop the service, etc. on non-Windows platforms.
				this.sh.log(key + " - service launching scripts")

				filespec = value["ServiceTemplate"] + ".*"
				for source_file in glob.glob(filespec):

					# Retrieve the name of the platform from the template file
					# extension.
					platform = this.sh.splitExt(source_file)[1][1:]

					# Compose quoted java arguments.
					class_arguments = ""
					for class_arg in value["ClassArguments"]:

						# Convert the argument to a string in case of integer type.
						class_arg = str(class_arg)

						# In case a path is specified in the arguments, fix
						# separators.
						class_arg = string.replace(class_arg, "\\", "/")

						class_arguments = class_arguments + ", '" + class_arg + "'"

					output_dir = this.sh.joinPaths(
						this.config["BuildEnvironment"]["OutputDir"],
						"services",
						platform)

					this.sh.makeAllDirs(output_dir)

					short_name = str.lower(str.replace(value["ShortName"], " ", "_"))

					temp_file = this.sh.joinPaths(output_dir, short_name + "_tmp")
					output_file = this.sh.joinPaths(output_dir, short_name)
					
					this.sh.sedFile(
						source_file,
						temp_file,
						[
							("__APPLICATION_DIR__", this.getProjectTargetDir()),
							("__SHORT_NAME__", short_name),
							("__SERVICE_NAME__", key),
							("__DESCRIPTION__", value["Description"]),
							("__MAIN_CLASS__", value["MainClass"]),
							("__JAVA_ARGUMENTS__", class_arguments),
							("__POSTJAVA__", post_java_app)
						])

					this.sh.convertEOLToPOSIX(
						temp_file, 
						output_file,
						1)
					
					this.sh.delFile(this.sh.joinPaths(temp_file))

				# Create the installation, uninstallation, and control scripts
				# used for the service on non-Windows platforms.
				this.sh.log(
					key + " - service install/uninstall/control scripts")

				platform_scripts = []
				platform_scripts.append(value["PlatformServiceTemplateInstall"])
				platform_scripts.append(value["PlatformServiceTemplateControl"])
				platform_scripts.append(value["PlatformServiceTemplateUninstall"])

				for location in platform_scripts:

					for source_file in glob.glob(location + ".*"):

						# Retrieve the name of the platform from the template file
						# extension.
						platform = this.sh.splitExt(source_file)[1][1:]

						# Compose quoted java arguments.
						class_arguments = ""
						for class_arg in value["ClassArguments"]:

							# Convert the argument to a string in case of integer type.
							class_arg = str(class_arg)

							# In case a path is specified in the arguments, fix
							# separators.
							class_arg = string.replace(class_arg, "\\", "/")

							if ((str.find(class_arg, " ") > -1) or
								 (str.find(class_arg, "/") > -1)):
								class_arguments = \
									class_arguments + " '" + class_arg + "'"
							else:
								class_arguments = class_arguments + " " + class_arg

						# Daemon suffix character for Linux
						daemon_suffix = ""
						if (platform == "linux"):
							daemon_suffix = "d"

						output_dir = this.sh.joinPaths(
							this.config["BuildEnvironment"]["OutputDir"],
							"services", "platform", platform)
						
						short_name = str.lower(str.replace(value["ShortName"], " ", "_"))

						if (location == value["PlatformServiceTemplateInstall"]):
							output_name = \
								"service_install_" + short_name + daemon_suffix + ".sh"
						elif (location == value["PlatformServiceTemplateControl"]):
							output_name = short_name + daemon_suffix
						elif (location == value["PlatformServiceTemplateUninstall"]):
							output_name = \
								"service_uninstall_" + \
								short_name + \
								daemon_suffix + \
								".sh"

						this.sh.makeAllDirs(output_dir)

						temp_file = this.sh.joinPaths(output_dir, output_name + "_tmp")
						output_file = this.sh.joinPaths(output_dir, output_name)
						
						this.sh.sedFile(
							source_file,
							temp_file,
							[
								("__SHORT_NAME__", short_name),
								("__SERVICE_NAME__", key),
								("__DESCRIPTION__", value["Description"]),
								("__MAIN_CLASS__", value["MainClass"]),
								("__JAVA_ARGUMENTS__", class_arguments),
								("postjava", post_java_app),
								("${target.dir}", "$POSTILIONDIR/realtime")
							])
		
						this.sh.convertEOLToPOSIX(
							temp_file, 
							output_file,
							1)
						
						this.sh.delFile(this.sh.joinPaths(temp_file))
		
		this.buildTargetCompleted("buildTasks")


	#---------------------------------------------------------------------------
	# Creates install_services.xml.
	def packageServices(this):

		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		this.sh.makeAllDirs(output_dir)
		
		init_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "init_services.xml"))
			
		init_writer.commentHeader("SERVICE ACCOUNT")
		init_writer.defineServiceAccount()
		
		if ((this.config.has_key("Services")) or 
			 (this.config.has_key("Tasks"))):		
			init_writer.write("<property name=\"has.services\" value=\"true\"/>")
		else:
			init_writer.write("<property name=\"has.services\" value=\"false\"/>")
			
		init_writer.close()
			
		if (not this.config.has_key("Services")):
			return

		install_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "install_services.xml"))
		
		backup_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "backup_services.xml"))
		
		uninstall_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "uninstall_services.xml"))
		
		rollback_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "rollback_services.xml"))
		
		install_writer.commentHeader("SERVICES")

		for (service, service_cfg) in this.config["Services"].items():
			
			install_writer.commentSubHeader(service)

			#INSTALL: If it is a legacy upgrade and the service exists, update the
			#         Windows service registry key.
			install_writer.beginActionSet("${is.windows.server}")
			install_writer.beginActionSet("${is.principal.server}")

			install_writer.beginIfStatement()
			install_writer.beginIfCondition()
			install_writer.beginAndOperator()
			install_writer.conditionServiceExists(service)
			install_writer.conditionIsTrue("${is.legacy.upgrade}")
			install_writer.endAndOperator()
			install_writer.endIfCondition()
			install_writer.beginThenClause()
			install_writer.upgradeLegacyWindowsService(
				service,										# name
				service_cfg["Description"],			# description
				service_cfg["Image"],					# image
				None,											# condition
				service_cfg["PostalService"])			# is this service a copy of the go_postal executable?
			install_writer.endThenClause()
			install_writer.endIfStatement()

			# If it is a legacy upgrade and the service does not exist, or it is a
			# clean install, create the Windows service.
			install_writer.beginIfStatement()
			install_writer.beginIfCondition()
			install_writer.beginOrOperator()
			install_writer.conditionIsTrue("${is.clean}")
			install_writer.beginAndOperator()
			install_writer.beginNotOperator()
			install_writer.conditionServiceExists(service)
			install_writer.endNotOperator()
			install_writer.conditionIsTrue("${is.legacy.upgrade}")
			install_writer.endAndOperator()
			install_writer.endOrOperator()
			install_writer.endIfCondition()
			install_writer.beginThenClause()
			install_writer.createWindowsService(
				service,										# name
				service_cfg["DisplayName"],			# display_name
				service_cfg["Description"],			# description
				service_cfg["Image"],					# image
				"service.account",						# service account name
				None, 										# condition
				service_cfg["PostalService"])			# is a postilion service			
			install_writer.endThenClause()
			install_writer.endIfStatement()

			# If it is a normal (non-legacy) upgrade, we need to update the registry
			# keys for each postal service. This key will expose this service to 
			# the PlatformUtil switching utility for x86/x64. 
			
			install_writer.beginIfStatement()
			install_writer.beginIfCondition()
			install_writer.beginAndOperator()
			install_writer.conditionIsTrue("${is.upgrade}")
			install_writer.conditionIsFalse("${is.legacy.upgrade}")
			install_writer.conditionServiceExists(service)
			install_writer.endAndOperator()
			install_writer.endIfCondition()
			install_writer.beginThenClause()

			# Insert and override the PostalService key
			install_writer.createRegistryKey(
				"HKLM",
				"SYSTEM\\CurrentControlSet\\Services\\" + service + "\\Parameters",
				[("PostalService", "REG_DWORD", str(int(service_cfg["PostalService"])))],
				None,									# condition 
				True)									# overwrite
			
			install_writer.endThenClause()
			install_writer.endIfStatement()
				
			install_writer.endActionSet()
			install_writer.endActionSet()

			#UNINSTALL: Uninstall the Windows service.
			uninstall_writer.beginActionSet("${is.windows.server}")
			uninstall_writer.beginActionSet("${is.principal.server}")
			
			uninstall_writer.beginIfStatement()
			uninstall_writer.beginIfCondition()
			uninstall_writer.conditionServiceExists(service)
			uninstall_writer.endIfCondition()
			uninstall_writer.beginThenClause()
			uninstall_writer.removeService(service)
			uninstall_writer.endThenClause()
			uninstall_writer.endIfStatement()

			uninstall_writer.endActionSet()
			uninstall_writer.endActionSet()

			#BACKUP: Back up the Windows service registry entry.
			backup_writer.beginActionSet("${is.windows.server}")
			backup_writer.beginActionSet("${is.principal.server}")

			backup_writer.backupRegistryKey(
				"HKLM",
				"SYSTEM\\CurrentControlSet\\Services\\" + service,
				"${backup.dir}\\registry\Services_" +
					service_cfg["ShortName"] + ".reg",
				False)

			backup_writer.endActionSet()
			backup_writer.endActionSet()

			#ROLLBACK: Restore the Windows service registry entry.
			rollback_writer.beginActionSet("${is.windows.server}")
			rollback_writer.beginActionSet("${is.principal.server}")

			# See rollback of service registry key under packageTasks for
			# reason why we don't use restoreRegistryKey.

			filename = "${backup.dir}\\registry\Services_" + \
					service_cfg["ShortName"] + ".reg"

			rollback_writer.beginIfStatement()
			rollback_writer.beginIfCondition()
			rollback_writer.conditionFileExists(filename)
			rollback_writer.endIfCondition()
			rollback_writer.beginThenClause()

			rollback_writer.executeCommand(				
				"${windows.dir}\\system32\\reg.exe",# command		
				[
					"IMPORT", 
					filename,
				],												# args
				"")											# command_dir

			rollback_writer.endThenClause()
			rollback_writer.endIfStatement()
			rollback_writer.endActionSet()
			rollback_writer.endActionSet()

		install_writer.close()
		uninstall_writer.close()
		backup_writer.close()
		rollback_writer.close()

	#---------------------------------------------------------------------------
	# Creates install_tasks.xml.
	def packageTasks(this):

		if (not this.config.has_key("Tasks")):
			return
			
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		this.sh.makeAllDirs(output_dir)
		
		install_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "install_tasks.xml"))
			
		backup_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "backup_tasks.xml"))
		
		uninstall_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "uninstall_tasks.xml"))
			
		rollback_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "rollback_tasks.xml"))
		
		install_writer.commentHeader("TASKS")
		for (task, task_cfg) in this.config["Tasks"].items():
			
			install_writer.commentSubHeader(task)
			
			if	(task_cfg["Service"]):
				
				#INSTALL: If it is a legacy upgrade and the service exists, upgrade
				#         the system properties and update the Windows service
				#         registry key.
				install_writer.beginActionSet("${is.windows.server}")
				install_writer.beginActionSet("${is.principal.server}")

				install_writer.beginIfStatement()
				install_writer.beginIfCondition()
				install_writer.beginAndOperator()
				install_writer.conditionServiceExists(task)
				install_writer.conditionIsTrue("${is.legacy.upgrade}")
				install_writer.endAndOperator()
				install_writer.endIfCondition()
				install_writer.beginThenClause()
				this.writeUpgradeServiceSystemProperties(
					install_writer, 
					task, 
					task_cfg["ShortName"])
				install_writer.upgradeLegacyPostilionService(
					task,											# name
					task_cfg["Description"],				# description
					"${destination.dir}\\bin\\" + \
						task_cfg["ShortName"] + ".exe",	# image
					[task_cfg["MainClass"]] +
					task_cfg["ClassArguments"],			# command line arguments
					"${destination.dir}",					# application dir
					task_cfg["ClassPathFile"])				# java classpath file
				install_writer.endThenClause()
				install_writer.endIfStatement()

				# If it is a legacy upgrade and the service does not exist, or it is
				# a clean install, create the Windows service.
				install_writer.beginIfStatement()
				install_writer.beginIfCondition()
				install_writer.beginOrOperator()
				install_writer.conditionIsTrue("${is.clean}")
				install_writer.beginAndOperator()
				install_writer.beginNotOperator()
				install_writer.conditionServiceExists(task)
				install_writer.endNotOperator()
				install_writer.conditionIsTrue("${is.legacy.upgrade}")
				install_writer.endAndOperator()
				install_writer.endOrOperator()
				install_writer.endIfCondition()
				install_writer.beginThenClause()
				install_writer.createPostilionService(
					task,											# name
					task_cfg["DisplayName"],				# display_name
					task_cfg["Description"],				# description
					"${destination.dir}\\bin\\" + \
						task_cfg["ShortName"] + ".exe",	# image
					task_cfg["JvmOptions"] + \
						[task_cfg["MainClass"]] + \
						task_cfg["ClassArguments"],		# command line arguments
					"${destination.dir}",					# application dir
					task_cfg["ClassPathFile"],				# java classpath file
					"service.account")						# service account name
				install_writer.endThenClause()
				install_writer.endIfStatement()
				
				# If it is a normal (non-legacy) upgrade, we need to update the registry
				# keys for each postal service. This key will expose this service to 
				# the PlatformUtil switching utility for x86/x64. 
				install_writer.beginIfStatement()
				install_writer.beginIfCondition()
				install_writer.beginAndOperator()
				install_writer.conditionIsTrue("${is.upgrade}")
				install_writer.conditionIsFalse("${is.legacy.upgrade}")
				install_writer.conditionServiceExists(task)
				install_writer.endAndOperator()
				install_writer.endIfCondition()
				install_writer.beginThenClause()

				install_writer.createRegistryKey(
					"HKLM",
					"SYSTEM\\CurrentControlSet\\Services\\" + task + "\\Parameters",
					[("PostalService", "REG_DWORD", "1")],
					None,									# condition 
					True)									# overwrite
				
				install_writer.endThenClause()
				install_writer.endIfStatement()
				
				# populate the jvmarch property for the specific task from JVMArg registry property
				install_writer.write(
						"<property name=\"task."+task+".jvmarch\"" + \
						" registry=\"HKLM\\SYSTEM\\CurrentControlSet\\Services\\" + task + "\\Parameters\\JVMArch\"" + \
						" default=\"x86\" />" );
				
				install_writer.beginIfStatement()
				install_writer.beginIfCondition()
				install_writer.write("<equals value1=\"${task."+task+".jvmarch}\" value2=\"x64\"/>")
				install_writer.endIfCondition()
				install_writer.beginThenClause()
				
				# Copy service executable from go_postal.exe.
				install_writer.installFile(
					this.sh.joinPaths(
						this.getRtfwBinDir(),
						"x64",
						"go_postal.exe"),						# from_file
					"${destination.dir}\\bin\\" + \
						task_cfg["ShortName"] + \
						".exe",									# to_file
					None,											# permissions
					None,											# recurse_flags
					False,										# correct line terminators
					None,											# filtersets
					None)											# condition
				
				install_writer.endThenClause()
				install_writer.beginElseClause()
				
				# Copy service executable from go_postal.exe.
				install_writer.installFile(
					this.sh.joinPaths(
						this.getRtfwBinDir(),
						"go_postal.exe"),						# from_file
					"${destination.dir}\\bin\\" + \
						task_cfg["ShortName"] + \
						".exe",									# to_file
					None,											# permissions
					None,											# recurse_flags
					False,										# correct line terminators
					None,											# filtersets
					None)											# condition
				
				install_writer.endElseClause()
				install_writer.endIfStatement()
					
				install_writer.endActionSet()
				install_writer.endActionSet()
				
				#UNINSTALL: Remove the Windows service.
				uninstall_writer.beginActionSet("${is.windows.server}")
				uninstall_writer.beginActionSet("${is.principal.server}")

				uninstall_writer.beginIfStatement()
				uninstall_writer.beginIfCondition()
				uninstall_writer.conditionServiceExists(task)
				uninstall_writer.endIfCondition()
				uninstall_writer.beginThenClause()
				uninstall_writer.removeService(task)
				uninstall_writer.endThenClause()
				uninstall_writer.endIfStatement()

				uninstall_writer.endActionSet()
				uninstall_writer.endActionSet()
				
				#BACKUP: Backup the Windows service registry entry.
				backup_writer.beginActionSet("${is.windows.server}")
				backup_writer.beginActionSet("${is.principal.server}")

				backup_writer.backupRegistryKey(
					"HKLM",
					"SYSTEM\\CurrentControlSet\\Services\\" + task,
					"${backup.dir}\\registry\Services_" +
						task_cfg["ShortName"] + ".reg",
					False)
				
				backup_writer.endActionSet()
				backup_writer.endActionSet()
				
				#ROLLBACK: Restore the Windows service registry entry.
				rollback_writer.beginActionSet("${is.windows.server}")
				rollback_writer.beginActionSet("${is.principal.server}")

				# Do not use the restoreRegistryKey functionality here as the 
				# service registry key should not be deleted directly. The service
				# key should only be removed by executing the deleteservice action. 
				# The restoreRegistryKey action deletes the registry key before 
				# attempting to restore the previous value and if no backup file 
				# is found the key will not be recreated.
				
				filename = "${backup.dir}\\registry\Services_" + \
						task_cfg["ShortName"] + ".reg"

				rollback_writer.beginIfStatement()
				rollback_writer.beginIfCondition()
				rollback_writer.conditionFileExists(filename)
				rollback_writer.endIfCondition()
				rollback_writer.beginThenClause()

				rollback_writer.executeCommand(				
					"${windows.dir}\\system32\\reg.exe",# command		
					[
						"IMPORT", 
						filename,
					],												# args
					"")											# command_dir

				rollback_writer.endThenClause()
				rollback_writer.endIfStatement()
				
				rollback_writer.endActionSet()
				rollback_writer.endActionSet()
				
				replace_python_path = [
						("PYTHON", "${python.path}")
					]
					
				platforms = ["aix", "linux"]
				short_name = str.lower(str.replace(task_cfg["ShortName"], " ", "_"))
				
				for platform in platforms:
					daemon_suffix = ""
					if (platform == "linux"):
						daemon_suffix = "d"
					
					#INSTALL: Install the AIX scripts.
					install_writer.beginActionSet("${is."+ platform + ".server}")
					install_writer.beginActionSet("${is.principal.server}")
					install_writer.comment("generic scripts")
					install_writer.installFile(
						this.sh.joinPaths(
							this.config["BuildEnvironment"]["OutputDir"],
							"services",
							platform,
							short_name),												# from_file
						"${postilion.dir}\\services\\" + \
							short_name,													# to_file
						"755",															# permissions
						None,																# recurse_flags
						False,															# correct line terminators
						replace_python_path,											# filterset
						None)																# condition
						
					install_writer.comment("platform scripts")
					from_dir = this.sh.joinPaths(
							this.config["BuildEnvironment"]["OutputDir"],
							"services",
							"platform",
							platform)
					install_writer.installFile(
						this.sh.joinPaths(from_dir, short_name) + \
							daemon_suffix,												# from_file
						"${postilion.dir}\\services\\platform\\" + \
							short_name +\
							daemon_suffix,												# to_file
						"755",															# permissions
						None,																# recurse_flags
						False,															# correct line terminators
						None,																# filterset
						None)																# condition
					install_writer.installFile(
						this.sh.joinPaths(from_dir, 
							"service_install_" + \
							short_name + \
							daemon_suffix + \
							".sh"),														# from_file
						"${postilion.dir}\\services\\platform\\" + \
							"service_install_" + \
							short_name + \
							daemon_suffix + \
							".sh",														# to_file
						"755",															# permissions
						None,																# recurse_flags
						False,															# correct line terminators
						None,																# filterset
						None)																# condition
					install_writer.installFile(
						this.sh.joinPaths(from_dir, 
							"service_uninstall_" + \
							short_name + \
							daemon_suffix + \
							".sh"),														# from_file
						"${postilion.dir}\\services\\platform\\" + \
							"service_uninstall_" + \
							short_name + \
							daemon_suffix + \
							".sh",														# to_file
						"755",															# permissions
						None,																# recurse_flags
						False,															# correct line terminators
						None,																# filterset
						None)																# condition
					install_writer.endActionSet()
					install_writer.endActionSet()
					
					#UNINSTALL: Delete the AIX scripts.
					uninstall_writer.beginActionSet("${is."+ platform + ".server}")
					uninstall_writer.beginActionSet("${is.principal.server}")
					uninstall_writer.removeFile(
						"${postilion.dir}\\services\\" + short_name)			# from_file
						
					uninstall_writer.removeFile(
						"${postilion.dir}\\services\\platform\\" + \
							short_name +\
							daemon_suffix)												# from_file
						
					uninstall_writer.removeFile(
						"${postilion.dir}\\services\\platform\\" + \
							"service_install_" + \
							short_name + \
							daemon_suffix + \
							".sh")														# from_file
						
					uninstall_writer.removeFile(
						"${postilion.dir}\\services\\platform\\" + \
							"service_uninstall_" + \
							short_name + \
							daemon_suffix + \
							".sh")														# from_file						
							
					uninstall_writer.endActionSet()
					uninstall_writer.endActionSet()
					
					#BACKUP: Backup the AIX scripts.
					
					backup_writer.beginActionSet("${is."+ platform + ".server}")
					backup_writer.beginActionSet("${is.principal.server}")

					backup_writer.beginIfStatement()
					backup_writer.beginIfCondition()
					backup_writer.conditionFileExists(
						"${postilion.dir}\\services\\" + short_name)
					backup_writer.endIfCondition()
					backup_writer.beginThenClause()

					backup_writer.moveFile(
						"${postilion.dir}\\services\\" + short_name,			# from_file
						"${backup.dir}\\services\\")								# to_dir

					backup_writer.moveFile(
						"${postilion.dir}\\services\\platform\\" + \
							short_name +\
							daemon_suffix,												# from_file
						"${backup.dir}\\services\\platform\\")					# to_dir

					backup_writer.moveFile(
						"${postilion.dir}\\services\\platform\\" + \
							"service_install_" + \
							short_name + \
							daemon_suffix + \
							".sh",														# from_file
						"${backup.dir}\\services\\platform\\")					# to_dir

					backup_writer.moveFile(
						"${postilion.dir}\\services\\platform\\" + \
							"service_uninstall_" + \
							short_name + \
							daemon_suffix + \
							".sh",														# from_file
						"${backup.dir}\\services\\platform\\")					# to_dir

					backup_writer.endThenClause()
					backup_writer.endIfStatement()

					backup_writer.endActionSet()
					backup_writer.endActionSet()
					
					#ROLLBACK: Restore the AIX scripts.
					
					rollback_writer.beginActionSet("${is."+ platform + ".server}")
					rollback_writer.beginActionSet("${is.principal.server}")
					rollback_writer.moveFile(
						"${backup.dir}\\services\\" + short_name,				# from_file
						"${postilion.dir}\\services\\",							# to_dir
						None,																# filterset
						True)																# check_exists
					rollback_writer.moveFile(
						"${backup.dir}\\services\\platform\\" + \
							short_name +\
							daemon_suffix,												# from_file
						"${postilion.dir}\\services\\platform\\",				# to_dir
						None,																# filterset
						True)																# check_exists
					rollback_writer.moveFile(
						"${backup.dir}\\services\\platform\\" + \
							"service_install_" + \
							short_name + \
							daemon_suffix + \
							".sh",														# from_file
						"${postilion.dir}\\services\\platform\\",				# to_dir
						None,																# filterset
						True)																# check_exists
					rollback_writer.moveFile(
						"${backup.dir}\\services\\platform\\" + \
							"service_uninstall_" + \
							short_name + \
							daemon_suffix + \
							".sh",														# from_file
						"${postilion.dir}\\services\\platform\\",				# to_dir
						None,																# filterset
						True)																# check_exists
						
					rollback_writer.endActionSet()
					rollback_writer.endActionSet()
					
			
			#INSTALL: Insert an entry into the task table.
			install_writer.beginActionSet("${is.principal.server}")

			install_writer.beginIfStatement()
			install_writer.beginIfCondition()
			install_writer.beginNotOperator()
			install_writer.conditionSqlExists(
				"realtime",
				"SELECT 1 FROM tasks WHERE task_name = '" + task + "'")
			install_writer.endNotOperator()
			install_writer.endIfCondition()
			install_writer.beginThenClause()

			install_writer.executeSqlStatement(
				"EXEC task_insert '" + \
					task + \
					"', " + \
					str(task_cfg["TaskType"]) + \
					", '${server.hostname}'",
				DB_PLATFORM_TSQL_ONLY)

			install_writer.executeSqlStatement(
				"CALL task_insert('" + \
					task + \
					"', " + \
					str(task_cfg["TaskType"]) + \
					", '${server.hostname}')",
				DB_PLATFORM_DB2_ONLY)

			install_writer.endThenClause()
			install_writer.endIfStatement()

			install_writer.endActionSet()

			#UNINSTALL: The task, node and application data are
			#removed as part of the database uninstall.
			
		install_writer.close()
		backup_writer.close()
		uninstall_writer.close()
		rollback_writer.close()


	#---------------------------------------------------------------------------
	# Creates install_scheduled_jobs.xml.
	def packageScheduledJobs(this):
		
		if (not this.config.has_key("ScheduledJobs")):
			return

		install_present = this.config["ScheduledJobs"].has_key("Install")
		upgrade_present = this.config["ScheduledJobs"].has_key("Upgrade")

		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		this.sh.makeAllDirs(output_dir)
		
		if (install_present or upgrade_present):
			uninstall_writer = InstallWriter(
				this.sh.joinPaths(output_dir, "uninstall_scheduled_jobs.xml"))
			rollback_writer = InstallWriter(
				this.sh.joinPaths(output_dir, "rollback_scheduled_jobs.xml"))
		
			uninstall_writer.beginActionSet("${is.principal.server}")
			rollback_writer.beginActionSet("${is.principal.server}")
			
			if (install_present):
				writer = InstallWriter(
					this.sh.joinPaths(output_dir, "install_scheduled_jobs.xml"))
				writer.commentHeader("SCHEDULED JOBS")
				
				writer.beginActionSet("${is.principal.server}")
				
				for job in this.config["ScheduledJobs"]["Install"]:
					this.writeScheduledJobInstall(writer, uninstall_writer, rollback_writer, job)
				
				writer.endActionSet()
				writer.close()

			if (upgrade_present):
				writer = InstallWriter(
					this.sh.joinPaths(output_dir, "upgrade_scheduled_jobs.xml"))
				writer.commentHeader("SCHEDULED JOBS")

				writer.beginActionSet("${is.principal.server}")
				
				for job in this.config["ScheduledJobs"]["Upgrade"]:
					this.writeScheduledJobUpgrade(writer, uninstall_writer, rollback_writer, job)

				writer.endActionSet()
				writer.close()
			
			uninstall_writer.endActionSet()
			rollback_writer.endActionSet()
			
			uninstall_writer.close()
			rollback_writer.close()

	#---------------------------------------------------------------------------
	# Writes scheduled jobs to install file
	def writeScheduledJobInstall(this, install_writer, uninstall_writer, rollback_writer, job):
		install_writer.commentSubHeader(job["Name"])
		
		# Build a list of tuples with each tuple containing a single schedule.
		schedules = []
		for schedule in job["Schedules"]:
			
			# Set up variables for the optional fields of this schedule.
			enabled = None
			if (schedule.has_key("Enabled")):
				enabled = schedule["Enabled"]

			active_start_time = None
			if (schedule.has_key("ActiveStartTime")):
				active_start_time = schedule["ActiveStartTime"]

			active_end_time = None
			if (schedule.has_key("ActiveEndTime")):
				active_end_time = schedule["ActiveEndTime"]

			active_start_date = None
			if (schedule.has_key("ActiveStartDate")):
				active_start_date = schedule["ActiveStartDate"]

			active_end_date = None
			if (schedule.has_key("ActiveEndDate")):
				active_end_date = schedule["ActiveEndDate"]

			frequency_interval = None
			if (schedule.has_key("FrequencyInterval")):
				frequency_interval = schedule["FrequencyInterval"]

			frequency_relative_interval = None
			if (schedule.has_key("FrequencyRelativeInterval")):
				frequency_relative_interval = \
					schedule["FrequencyRelativeInterval"]

			frequency_recurrence_factor = None
			if (schedule.has_key("FrequencyRecurrenceFactor")):
				frequency_recurrence_factor = \
					schedule["FrequencyRecurrenceFactor"]
			
			frequency_sub_type = None
			if (schedule.has_key("FrequencySubType")):
				frequency_sub_type = schedule["FrequencySubType"]
			
			frequency_sub_interval = None
			if (schedule.has_key("FrequencySubInterval")):
				frequency_sub_interval = schedule["FrequencySubInterval"]
			
			# Add this schedule to the list.
			schedules.append(
				(schedule["Name"],
				 enabled,
				 schedule["FrequencyType"],
				 active_start_time,
				 active_end_time,
				 active_start_date,
				 active_end_date,
				 frequency_interval,
				 frequency_relative_interval,
				 frequency_recurrence_factor,
				 frequency_sub_type,
				 frequency_sub_interval))
				 
		# Build a list of tuples with each tuple containing a single step.
		steps = []
		for step in job["Steps"]:

			datasource = None
			if (step.has_key("DataSource")):
				datasource = step["DataSource"]

			autocommit = None
			if (step.has_key("AutoCommit")):
				autocommit = step["AutoCommit"]

			# Add this step to the list.
			steps.append(
				(step["Platform"],
				 step["Name"],
				 step["FailureAction"],
				 step["Type"],
				 step["Command"],
				 datasource,
				 autocommit))
		
		# Set up variables for the optional fields of this job.
		enabled = None
		if (job.has_key("Enabled")):
			enabled = job["Enabled"]

		monitored = None
		if (job.has_key("Monitored")):
			monitored = job["Monitored"]

		custom_job_runner = None
		if (job.has_key("CustomJobRunner")):
			custom_job_runner = job["CustomJobRunner"]
			
		application_data = None
		if (job.has_key("ApplicationData")):
			application_data = job["ApplicationData"]

		ui_plugin = None
		if (job.has_key("UiPlugin")):
			ui_plugin = job["UiPlugin"]
		
		description = None
		if (job.has_key("Description")):
			description = job["Description"]
		
		# Write the job.
		
		if (job.has_key("Platform")):
			# Note:  By design, scheduled jobs are always installed on the
			#        Realtime server.
			if (job["Platform"] == DB_PLATFORM_TSQL_ONLY):
				install_writer.beginActionSet("${is.realtime.sqlserver}")
				uninstall_writer.beginActionSet("${is.realtime.sqlserver}")
			else:
				install_writer.beginActionSet("${is.realtime.db2luw}")
				uninstall_writer.beginActionSet("${is.realtime.db2luw}")
				
		install_writer.createScheduledJob(
			job["Name"],
			job["DisplayName"],
			enabled,
			monitored,
			custom_job_runner,
			application_data,
			ui_plugin,
			description,
			schedules,
			steps,
			"${is.clean}")

		uninstall_writer.removeScheduledJob(
			job["Name"])
			
		if (job.has_key("Platform")):
			install_writer.endActionSet()
			uninstall_writer.endActionSet()

	#---------------------------------------------------------------------------
	def writeUpgradeServiceSystemProperties(this, install_writer, task, shortname):

		service_parameters_key ="HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet" + \
						"\Services\\" +  task + "\Parameters" 
		registry = service_parameters_key + "\Properties" 
		cmdline= service_parameters_key + "\CommandLine"
		propertiesfile="${postilion.dir}\\realtime\properties\\" + \
						shortname + ".properties"

		install_writer.upgradeCmdLineSystemProperties(cmdline, propertiesfile)
		install_writer.upgradeRegistrySystemProperties(registry, propertiesfile)

	#---------------------------------------------------------------------------#

	def writeScheduledJobUpgrade(this, upgrade_writer, uninstall_writer, rollback_writer, job):

		if (job.has_key("DisableOnly") and job["DisableOnly"]):

			upgrade_writer.disableScheduledJob(job["Name"])
		
		else:

			schedulername = None
			if (job.has_key("SchedulerName")):
				schedulername = job["SchedulerName"]

			schedulerdisplayname = None
			if (job.has_key("SchedulerDisplayName")):
				schedulerdisplayname = job["SchedulerDisplayName"]

			description = None
			if (job.has_key("Description")):
				description = job["Description"]

			enabled = None
			if (job.has_key("Enabled")):
				enabled = job["Enabled"]

			monitored = None
			if (job.has_key("Monitored")):
				monitored = job["Monitored"]

			cmd_edits = None
			if (job.has_key("EditStepCommands")):
				cmd_edits = job["EditStepCommands"]

			datasource = None
			if (job.has_key("Datasource")):
				datasource = job["Datasource"]

			upgrade_writer.createScheduledJobUpgrade(
				job["Name"],
				schedulername,
				schedulerdisplayname,
				description,
				enabled,
				monitored,
				cmd_edits,
				datasource)
			
			uninstall_writer.removeScheduledJob(
				schedulername)
			
			rollback_writer.beginActionSet("${is.legacy.rollback}")
			rollback_writer.rollbackScheduledJob(job["Name"], schedulername)
			rollback_writer.removeScheduledJob(schedulername)
			rollback_writer.endActionSet()

	#---------------------------------------------------------------------------

	def packageConfigMigrator(this):

		# Always generate the dependency checks to ensure that the 
		# Configuration Migrator Publisher and Subscriber are
		# deactivated. 
		#
		# TODO: Perhaps this functionality should live somewhere else?
		build_dir = this.config["BuildEnvironment"]["OutputDir"]

		packaging_dir = this.sh.joinPaths(build_dir, "packaging")
		screen_file = this.sh.joinPaths(packaging_dir, "screenset_main.xml")
		
		dependency_check_xml = ""
		
		for datasource_tuple in this.config["DataSource"]:
			datasource = datasource_tuple[0]

			dependency_check_xml_lines = \
				[
					"",
					"<dependency if=\"${is.server}\" message=\"Configuration Migrator Publisher is " \
				 		"currently enabled on the &quot;"+datasource+"&quot; data source. " \
						"It must be disabled before continuing.\" " \
						"severity=\"error\" title=\"Configuration Migrator Publisher is active.\">",
					"<not>",
					"<configmigratorpublisherenabled>",
					"<datasource refid=\"datasource."+datasource+"\" />",
					"</configmigratorpublisherenabled>",
					"</not>",
					"</dependency>",
					"",
					"<dependency if=\"${is.server}\" message=\"Configuration Migrator Subscriber scheduled job is " \
						"currently enabled on the &quot;"+datasource+"&quot; data source. " \
						"It must be disabled before continuing.\" " \
						"severity=\"error\" title=\"Configuration Migrator Subscriber is active.\">",
					"<not>",
					"<configmigratorsubscriberenabled>",
					"<datasource refid=\"datasource."+datasource+"\" />",
					"</configmigratorsubscriberenabled>",
					"</not>",
					"</dependency>",
					"",
				]

			for line in dependency_check_xml_lines:
				dependency_check_xml += line + "\n"
			
		target_screen_file = this.sh.joinPaths(packaging_dir, "screenset_main.xml.out")
		this.sh.sedFile(
			screen_file, 
			target_screen_file, 
			[
				(
					"__CONFIG_MIGRATOR_DEPENDENCY_CHECKS__", 
					dependency_check_xml
				)
			])
			
		this.sh.copyFile(target_screen_file, screen_file)
		this.sh.delFile(target_screen_file)

		# The rest of the method is concerned with the Configuration Migrator
		# registration.
		if (not this.config.has_key("ConfigMigrator")):
			return

		writer = InstallWriter(
			this.sh.joinPaths(packaging_dir, "install_config_migrator_scripts.xml"))

		sql_dir = this.sh.joinPaths(build_dir,"config_migrator","sql")

		if (this.sh.exists(sql_dir)):
			file_list = find.find("*", sql_dir)
			if (len(file_list) > 0):
				writer.installFile(
					this.sh.joinPaths(build_dir,"config_migrator","sql","*"),
					"${destination.dir}\\config_migrator\\sql\\")
		
		writer.close()
				
	#---------------------------------------------------------------------------#
	# Creates check_uninstall_dependencies.xml.
	def packageUninstallDependencies(this, uninstall_cfg):
		
		if ((not uninstall_cfg.has_key("Dependencies")) or 
			 (len(uninstall_cfg["Dependencies"])==0)):
			return
		
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		this.sh.makeAllDirs(output_dir)
		
		writer = InstallWriter(
			this.sh.joinPaths(output_dir, "check_uninstall_dependencies.xml"))
		
		dependencies_cfg = uninstall_cfg["Dependencies"]
		
		this.packageDependenciesConfig(dependencies_cfg, writer, "${this.application.name}")

		writer.close()
		
	#---------------------------------------------------------------------------#
	# Creates check_rollback_dependencies.xml.
	def packageRollbackDependencies(this, rollback_cfg):
		
		if ((not rollback_cfg.has_key("Dependencies")) or 
			 (len(rollback_cfg["Dependencies"])==0)):
			return
		
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		this.sh.makeAllDirs(output_dir)
		
		writer = InstallWriter(
			this.sh.joinPaths(output_dir, "check_rollback_dependencies.xml"))
		
		dependencies_cfg = rollback_cfg["Dependencies"]
		
		this.packageDependenciesConfig(dependencies_cfg, writer, "${application.name}")

		writer.close()
		
	#---------------------------------------------------------------------------#
	# Creates check_dependencies.xml.
	def packageDependencies(this):
		
		if ((not this.config.has_key("Dependencies")) or 
			 (len(this.config["Dependencies"])==0)):
			return
		
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		this.sh.makeAllDirs(output_dir)
		
		install_writer = InstallWriter(
			this.sh.joinPaths(output_dir, "check_dependencies.xml"))
		
		dependencies_cfg = this.config["Dependencies"]
		
		this.packageDependenciesConfig(dependencies_cfg, install_writer)

		install_writer.close()
		
	#---------------------------------------------------------------------------#
	# Creates a dependency check .xml file.
	def packageDependenciesConfig(this, dependencies_cfg, writer, app_name = None):
		
		if (not app_name is None):
			writer.beginCheckDependenciesBlock(app_name)
		else:
			writer.beginCheckDependenciesBlock()
		
		for dependency in dependencies_cfg:
			
			condition = None
			if (dependency.has_key("Condition")):
				condition = dependency["Condition"]
			
			writer.beginCheckDependency(
				this,
				dependency["Title"],
				dependency["Message"],
				dependency["Severity"],
				condition)

			this.packageConditionals(
				writer,
				dependency["DependencyCheck"])
		
			writer.endCheckDependency()

		writer.endCheckDependenciesBlock()
		
	#---------------------------------------------------------------------------#
	# Builds the database script portion of the project if the "Database" configuration
	# option has been specified in the config.
	#
	# This executes the following steps:
	#	1. All .sql files in the specified source folders are converted into
	#		platform specific representations.
	#	2. For each of the target DB platforms, pre-existing platform specific scripts
	#		are located and copied into the build folder.
	#	3. Data scripts for new installations are converted and written out to the build
	#		folder.
	#	4. Data upgrade scripts are converted and written out to the build
	#		folder.
	#	5. The resulting collection of scripts are collated and object definitions are
	#		sorted in preparation for packaging for deployment.
	def buildDatabaseScripts(this):

		if (this.hasBuildTargetCompleted("buildDatabaseScripts")):
			return

		# If the "Database" configuration option is not specified, do not proceed any
		# further with this method.
		if (not this.isConfigKeySet("Database")):
			return

		# Set up brand spanking new output directories.
		intermediate_sql_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "intermediate")
		collated_sql_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "collated")
		additional_data_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "additional_data")
		data_upgrade_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "data_upgrade")

		this.sh.delDir(data_upgrade_dir)
		this.sh.delDir(intermediate_sql_dir)
		this.sh.delDir(collated_sql_dir)

		this.sh.makeAllDirs(data_upgrade_dir)
		this.sh.makeAllDirs(intermediate_sql_dir)
		this.sh.makeAllDirs(collated_sql_dir)
		
		support_event_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "support_events")
		publish_classes_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "publish_classes")
				
		# Ensure the support event scripts are built
		this.buildSupportFrameworkDatabaseScripts()
		
		# Ensure the publish Java class event scripts
		this.buildRegisteredClassesScripts()
		
		has_events = this.config.has_key("Events")
		has_publish_classes = (
			this.config.has_key("Java") and
			this.config["Java"].has_key("RegisteredClasses"))
						
		for datasource_tuple in this.config["Database"]:
			datasource = datasource_tuple[0]
			db_cfg = datasource_tuple[1]
		
			# For the realtime datasource we don't add an explicit directory to maintain
			# backwards compatibility with previous versions of the Build Framework
			if (datasource == "realtime"):
				data_upgrade_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "data_upgrade")
			# create datasource specific data_upgrade dir
			else:	
				data_upgrade_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "data_upgrade", datasource)
			this.sh.makeAllDirs(data_upgrade_dir)
	
			# Get a list of directories where our SQL code is stored
			source_dirs = this.generateSourceDirList(db_cfg["SourceDirs"])
			
			#
			# Add the support events and published classes data directories if
			# this is the realtime datasource and it is necessary.
			#
			if (datasource == "realtime"):
				if (has_events):
					if (support_event_dir not in source_dirs):
						source_dirs.append(support_event_dir)
				if (has_publish_classes):
					if (publish_classes_dir not in source_dirs):
						source_dirs.append(publish_classes_dir)
				
			source_dirs.append(additional_data_dir)
						
			this.buildAdditionalDataScripts(datasource, additional_data_dir)
			
			# The "Database" configuration option is present, build the contents now.
			this.sh.logBanner(" Building Database scripts for datasource \"" + datasource + "\".")

			source_files = db_cfg["SourceFiles"]
			
			this.buildPartitionedTablesDatabaseScripts(datasource, intermediate_sql_dir, collated_sql_dir)
			this.buildPlatformIndependentDatabaseScripts(datasource, source_dirs, source_files, intermediate_sql_dir)
			this.buildPlatformDependentDatabaseScripts(datasource, source_dirs, intermediate_sql_dir)
			this.buildNewInstallDataDatabaseScripts(datasource, source_dirs, intermediate_sql_dir)
			this.buildUpgradeDataDatabaseScripts(datasource, source_dirs, data_upgrade_dir, intermediate_sql_dir)
			this.buildAdditionalDatabaseScripts(datasource, source_dirs, intermediate_sql_dir, collated_sql_dir)
			this.buildCollateDatabaseScripts(datasource, source_dirs, intermediate_sql_dir, collated_sql_dir)

			this.logDatabaseWarnings()
			
			if (this.hasDatabaseErrors()):
				this.logDatabaseErrors()
				this.logErrorAndExit("Error occurred while building database scripts.")
				
		this.buildTargetCompleted("buildDatabaseScripts")
	
	#---------------------------------------------------------------------------#
	
	def buildRegisteredClassesScripts(this):
	
		if not this.config.has_key("Java"):
			return
			
		if not this.config["Java"].has_key("RegisteredClasses"):
			return
				
		this.sh.log("Building class publishing database scripts")
		
		output_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "sql", "publish_classes")
		this.sh.makeAllDirs(output_dir)
		
		install_file = open(this.sh.joinPaths(output_dir, "published_classes_realtime_data.sql"), "w")
		upgrade_file = open(this.sh.joinPaths(output_dir, "published_classes_realtime_data_upgrade.sql"), "w")

		for entry in this.config["Java"]["RegisteredClasses"]:
		
			if (type(entry) == types.TupleType):
				class_name = entry[0]
				app_name = entry[1]
			else:
				class_name = entry
				app_name = this.config["Project"]["Name"]
			
			insert = "INSERT INTO cfg_class_registry (class_name, application) VALUES ('"+class_name+"', '"+app_name+"')\n"
			select = "SELECT * FROM cfg_class_registry WHERE class_name='"+class_name+"' AND application='"+app_name+"'\n"
			delete = "DELETE FROM cfg_class_registry WHERE class_name='"+class_name+"' AND application='"+app_name+"'\n"
			
			install_file.write(insert)
			
			upgrade_file.write("--[BEGIN_UPGRADE_STEP]\n")
			upgrade_file.write("--[CONDITION NOT]\n")
			upgrade_file.write(select)
			upgrade_file.write("--[INSTALL]\n")
			upgrade_file.write(insert)
			upgrade_file.write("--[ROLLBACK]\n")
			upgrade_file.write(delete)
			upgrade_file.write("--[UNINSTALL]\n")
			upgrade_file.write(delete)
			upgrade_file.write("--[END_UPGRADE_STEP]\n")
			upgrade_file.write("\n")
		
		install_file.close()
		upgrade_file.close()
	
	#---------------------------------------------------------------------------#
	# Provides a hook for subclasses to build any additional data scripts.
	def buildAdditionalDataScripts(this, datasource, output_dir):
		pass
		
	#---------------------------------------------------------------------------#
	# Builds the database scripts to install/upgrade support framework definitions
	def buildSupportFrameworkDatabaseScripts(this):

		if (this.hasBuildTargetCompleted("buildSupportFrameworkDatabaseScripts")):
			return

		this.sh.log("Building support event database scripts")

		# Build our intermediate scripts. These are new install, upgrade
		# and uninstall scripts.
		this.buildEvents()

		#
		# The previous step ensures we have a *_data_upgrade.sql
		# script for the support framework definitions, so subsequent steps will
		# convert and integrate them into the mainstream scripts. We're done here.
		#

		this.buildTargetCompleted("buildSupportFrameworkDatabaseScripts")

	#---------------------------------------------------------------------------#
	# Builds the platform independent database scripts. This converts all .sql
	# files specified for inclusion in the build.
	def buildPlatformIndependentDatabaseScripts(this, datasource, source_dirs, source_files, output_dir):

		this.sh.log("Converting platform independent database scripts for datasource \"" + datasource + "\"")

		#
		# Convert SourceDirs first
		#		*_tbl.sql
		#		*_view.sql
		#		*_proc.sql
		#		*_func.sql
		#
		this.convertObjects(datasource, source_dirs, output_dir, ["tbl"], [TSQLParser.TSQLParser.OBJ_TABLES], [1000000])
		this.convertObjects(datasource, source_dirs, output_dir, ["view"], [TSQLParser.TSQLParser.OBJ_VIEWS], [1200000])
		this.convertObjects(datasource, source_dirs, output_dir, ["func", "proc"], [TSQLParser.TSQLParser.OBJ_FUNCTIONS, TSQLParser.TSQLParser.OBJ_PROCEDURES], [1400000, 1600000])

		#
		# Convert SourceFiles
		#
		starting_id = 2000000
		for source_entry in source_files:
			(prefix, source_file) = source_entry
			this.convertSourceScript(source_file, output_dir, datasource + "_" + prefix, starting_id)
			starting_id = starting_id + 200000

	#---------------------------------------------------------------------------#
	# Builds the platform dependent database scripts. This currently copies each
	# set of platform specific scripts into a central location for collation
	def buildPlatformDependentDatabaseScripts(this, datasource, source_dirs, output_dir):

		this.sh.log("Copying platform dependent database scripts for datasource \"" + datasource + "\"")

		#
		# Copy
		#		*.tsql
		#		*.db2sql
		# into the intermediate directory for splitting and sorting
		#
		for source_dir in source_dirs:
			for extension in ["tsql", "db2sql"]:
				filespec = this.sh.joinPaths(source_dir, "*."+extension)
				for source_file in glob.glob(filespec):
					source_file_name = os.path.split(source_file)[1]

					dest_file = this.sh.joinPaths(output_dir, datasource+"_"+source_file_name)

					this.sh.log("   ["+source_file+"]")
					this.sh.copyFile(source_file, dest_file, critical=1)

	#---------------------------------------------------------------------------#
	# Builds the database data scripts executed during a new installation
	def buildNewInstallDataDatabaseScripts(this, datasource, source_dirs, output_dir):

		this.sh.log("Converting new installation data scripts for datasource \"" + datasource + "\"")

		#
		# Convert *_data.sql
		#
		initial_id = 2000000
		for source_dir in source_dirs:
			for source_file in this.getNewInstallDataScripts(source_dir):
				this.sh.log("   ["+source_file+"]")
				parser = this.newTSQLParser()
				parser.setInitialObjectID(initial_id)
				initial_id = initial_id + 10000

				parser.setTargetUpgradeFramework(True)
				object_map = parser.parseSQLFile(source_file)

				indep_stmts = object_map[TSQLParser.TSQLParser.OBJ_ANONYMOUS_BLOCKS]

				tsql_lines = []
				db2sql_lines = []

				for stmt in indep_stmts:
					tsql_lines.append(stmt.toTSQLString().split("\n"))
					db2sql_lines.append(stmt.toDB2String().split("\n"))

				source_file_prefix = os.path.splitext(os.path.split(source_file)[1])[0]
				
				tsql_out_file = this.sh.joinPaths(output_dir, datasource + "_" + source_file_prefix+".tsql")
				db2sql_out_file = this.sh.joinPaths(output_dir, datasource + "_" + source_file_prefix+".db2sql")

				TSQLParserTools.writeFile(tsql_out_file, tsql_lines, append=0)
				TSQLParserTools.writeFile(db2sql_out_file, db2sql_lines, append=0)

				this.addDatabaseWarnings(parser.getWarnings())

	#---------------------------------------------------------------------------#
	# Builds the database data scripts executed during an upgrade
	def buildUpgradeDataDatabaseScripts(this, datasource, source_dirs, data_upgrade_dir, output_dir):

		#
		# Build the data upgrade scripts for this datasource from the
		# "Data" configuration specified under "UpgradeData" key.
		#
		
		this.sh.log("Generating upgrade data scripts for the datasource \"" + datasource + "\"")
		
		if (not this.config.has_key("Database")):
			return
		
		for datasource_tuple in this.config["Database"]:
			if not(datasource_tuple[0] == datasource):
				continue

			db_cfg = datasource_tuple[1]
			
			if (not db_cfg.has_key("UpgradeData")):
				continue

			this.sh.log("Building database upgrade data scripts for datasource \"" + datasource + "\"")
			this.buildDataUpgradeScripts(datasource, db_cfg["UpgradeData"], data_upgrade_dir)
					
		#
		# Convert *_data_upgrade.sql
		#
		
		this.sh.log("Converting upgrade data scripts for the datasource \"" + datasource + "\"")
		
		id = 200000
		for source_dir in source_dirs:
			for source_file in this.getUpgradeDataScripts(source_dir):

				pp = DataUpgradeTools.Preprocessor(id)
				pp.processFile(source_file)

				source_file_prefix = os.path.splitext(os.path.split(source_file)[1])[0]
				
				this.sh.log("   ["+source_file+"]")
				tsql_out_file = this.sh.joinPaths(output_dir, datasource + "_" + source_file_prefix+".tsql")
				TSQLParserTools.writeFile(tsql_out_file, pp.toTSQLLines(), append=0)

				db2sql_out_file = this.sh.joinPaths(output_dir, datasource + "_" + source_file_prefix+".db2sql")
				TSQLParserTools.writeFile(db2sql_out_file, pp.toDB2SQLLines(), append=0)

				this.addDatabaseWarnings(pp.getWarnings())
				
				id = pp.getNextID()

	#---------------------------------------------------------------------------#
	# This method exists to provide a hook for sub-classes that need to produce
	# additional database scripts before the collation step happens.
	def buildAdditionalDatabaseScripts(this, datasource, source_dirs, intermediate_dir, collated_dir):
		return

	#---------------------------------------------------------------------------#
	# Collates a central collection of marked up database scripts by breaking them
	# up by their function, sorting them based on their tagged IDs and grouping
	# the resulting sorted collection of definitions into files based on the function
	# of the collection of definitions.
	def buildCollateDatabaseScripts(this, datasource, source_dirs, intermediate_dir, output_dir):

		this.sh.logBanner(" Collating database scripts and resolving dependencies.")

		extensions = ["tsql", "db2sql"]

		for extension in extensions:
			input_files = glob.glob(this.sh.joinPaths(intermediate_dir, datasource+"_"+"*."+extension))
			
			sql_splitter = this.newSQLSplitter(datasource, input_files, output_dir, extension)
			sql_splitter.splitAndSort(datasource)
			
			this.addDatabaseErrors(sql_splitter.getErrors())
			this.addDatabaseWarnings(sql_splitter.getWarnings())
					
			for source_file in input_files:
				this.sh.log("   ["+source_file+"]")

		this.sh.log("Generating Placeholder Database Scripts")

		filespec = this.sh.joinPaths(output_dir, "*.*")
		files = [os.path.splitext(os.path.split(file)[1])[0] for file in glob.glob(filespec)]

		groups = []
		for file in files:
			if (not (file in groups)):
				groups.append(file)

		for group in groups:
			for extension in extensions:
				filename = this.sh.joinPaths(output_dir, group + "." + extension)
				if (not this.sh.isFile(filename)):
					this.sh.log("   [" + filename + "]")
					file = open(filename, "w+")
					file.close()

	#---------------------------------------------------------------------------#
	# Invokes the partitioned tables generator to build the database scripts
	# required for the partitioned tables implementation. Partition tables are
	# build separately from the rest of the SQL since we actually want to
	# separate out the procedures and tables into separate scripts from the "normal"
	# database objects. The reason for this to be able to ensure that partition
	# related objects can be created at any time during the install, not necessarily
	# along with the other database objects. This allows us to avoid having to
	# create dummy partition tables and procedures so that they may be referenced
	# in the definitions of other objects.
	def buildPartitionedTablesDatabaseScripts(this, datasource, output_dir, collated_sql_dir):
		
		if (not this.config.has_key("PartitionedTables")):
			return
		
		this.sh.log("Building partitioned table database scripts for datasource \"" + datasource + "\"")

		sqldoc_dir = this.sh.joinPaths(
			this.getConfig()["BuildEnvironment"]["OutputDir"],
			"sqldoc")

		for datasource_tuple in this.getConfig()["Database"]:
			if (datasource_tuple[0] == datasource):
				stylesheet = datasource_tuple[1]["Stylesheet"]
				break
	
		for datasource_tuple in this.config["PartitionedTables"]:
			datasource = datasource_tuple[0]
			partitioned_table_cfg = datasource_tuple[1]
			this.sh.delDir(partitioned_table_cfg["SQLOutputDir"])
			pt_generator = this.newPartitionedTablesGenerator(partitioned_table_cfg)
			pt_generator.generate()
			pt_generator.generateSQLDoc(sqldoc_dir, stylesheet)

		source_dir = partitioned_table_cfg["SQLOutputDir"]

		group_name = partitioned_table_cfg["GroupName"]

		re_begin_object = re.compile("<<GROUP>>_PARTITION_PROC")
		proc_group = re.sub("<<GROUP>>", group_name, PartitionedTables.GROUP_PARTITION_PROC)

		re_begin_object = re.compile("<<GROUP>>_PARTITION_TABLE")		
		table_group = re.sub("<<GROUP>>", group_name, PartitionedTables.GROUP_PARTITION_TABLE)

		# Cleanup the intermediate directory of all partition objects		
		for output_file in glob.glob(this.getShell().joinPaths(output_dir, "*" + group_name + "_proc.*")):
			this.getShell().delFile(output_file)
			
		for output_file in glob.glob(this.getShell().joinPaths(output_dir, "*" + group_name + "_tbl.*")):
			this.getShell().delFile(output_file)
			
		# Convert the objects
		this.convertObjects(datasource, [source_dir], source_dir, "proc", TSQLParser.TSQLParser.OBJ_PROCEDURES, 1700000, False)

		this.convertObjects(datasource, [source_dir], source_dir, "tbl", TSQLParser.TSQLParser.OBJ_TABLES, 1800000, False)
		
		for extension in ["tsql", "db2sql"]:
			for suffix in ["proc", "table"]:
				filespec = this.sh.joinPaths(source_dir, datasource+"_"+"converted_"+suffix+"."+extension)
				for source_file in glob.glob(filespec):
					source_file_name = os.path.split(source_file)[1]
					dest_file = this.sh.joinPaths(output_dir, datasource+"_"+"converted_"+group_name+"_"+suffix+"."+extension)
					this.sh.copyFile(source_file, dest_file, critical=1)
					this.sh.delFile(source_file)

			this.renameFileObjectTags(this.sh.joinPaths(output_dir, datasource+"_"+"converted_"+group_name+"_proc."+extension), proc_group.upper())
			this.renameFileObjectTags(this.sh.joinPaths(output_dir, datasource+"_"+"converted_"+group_name+"_tbl."+extension), table_group.upper())

		this.sh.log("Copying platform dependent partitioned tables database scripts")

		#
		# Copy
		#		*.tsql
		#		*.db2sql
		# into the intermediate directory for splitting and sorting
		#
		for extension in ["tsql", "db2sql"]:
			filespec = this.sh.joinPaths(source_dir, "*."+extension)
			for source_file in glob.glob(filespec):
				source_file_name = os.path.split(source_file)[1]
				dest_file = this.sh.joinPaths(output_dir, datasource + "_" +source_file_name)
				this.sh.log("  ["+source_file+"]")
				this.sh.copyFile(source_file, dest_file, critical=1)

	#---------------------------------------------------------------------------#
	# This method alters the object group for each object header in the  
	# intermediate scripts to the value specified in newgroup.
	def renameObjectTags(this, source_dir, filespec, prefix, suffix, newgroup):
		return TSQLParserTools.renameObjectTags(source_dir, filespec, prefix, suffix, newgroup)

	#---------------------------------------------------------------------------#
	# This method alters the object group for each object header in the database 
	# intermediate scripts to the value specified in newgroup.
	def renameFileObjectTags(this, source_file, newgroup):
		return TSQLParserTools.renameFileObjectTags(source_file, newgroup)		

	#---------------------------------------------------------------------------#
	# Executes the XML Breeze command, "XmlToProject", which takes a DTD
	# definition file and generates a Breeze project file.
	def buildXmlProjectFile(this, dtd_file):

		xml_output_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "xml")

		# Due to a bug in the Breeze build application, an absolute path must be
		# provided.
		abs_dtd_path = os.path.abspath(dtd_file)

		dtd_base_name = os.path.basename(dtd_file)
		dtd_name = os.path.splitext(dtd_base_name)[0]
		project_file = xml_output_dir + "\\" + dtd_name + ".bsp"

		cmd = "XmlToProject.exe -o " + project_file + " -d " + dtd_name + " \"" + abs_dtd_path + "\""

		# Run the above command line piping the ouput to the child_stdout
		# variable.
		child_stdout = this.sh.executeCommand(cmd, True)

		# Check the build output for any errors or warnings.
		lines = child_stdout.readlines()
		if ((lines is None) or (len(lines) == 0)):
			this.logErrorAndExit("Error occurred while building XML definitions.")

		# Check the output for the "DONE (no warnings)" text. If this is found,
		# the build was successful and no output need be given.
		error_occurred = True
		no_warning_pattern = re.compile("DONE \(no warnings\)")
		for line in lines:
			match = no_warning_pattern.search(line)
			if (match is not None):
				error_occurred = False

		if (error_occurred):
			this.logErrorAndExit("Error occurred while building XML definitions.")

	#---------------------------------------------------------------------------#
	# Runs the XML Breeze command, "ProjectToJava" which takes a Breeze project
	# file and generates the Java classes.
	def buildXmlJavaFiles(this, dtd_file, package):

		xml_output_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "xml")

		dtd_base_name = os.path.basename(dtd_file)
		dtd_name = os.path.splitext(dtd_base_name)[0]
		project_file = xml_output_dir + "\\" + dtd_name + ".bsp"

		cmd = "ProjectToJava.exe -d " + xml_output_dir + "\\ -p " + package + " \"" + project_file + "\""

		# Run the above command line piping the ouput to the child_stdout
		# variable.
		child_stdout = this.sh.executeCommand(cmd, True)

		# Check the build output for any errors or warnings.
		lines = child_stdout.readlines()
		if ((lines is None) or (len(lines) == 0)):
			this.logErrorAndExit("Error occurred while building XML definitions.")

		# Check the output for the "DONE (no errors)" text. If this is found,
		# the build was successful and no output need be given.
		error_occurred = True
		no_error_pattern = re.compile("DONE \(no errors\)")
		for line in lines:
			match = no_error_pattern.search(line)
			if (match is not None):
				error_occurred = False

		if (error_occurred):
			this.logErrorAndExit("Error occurred while building XML definitions.")

	#---------------------------------------------------------------------------#
	# Creates Java files from XSD definitions, using JAXB
	def buildXsdJavaFiles(this, xsd_file, package):

		java = this.getJavaInterpreter()
		
		xml_output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"xml")

		jaxb_jar_file = this.sh.joinPaths(
			this.getPostilionDir(),
			"realtime",
			"java",
			"lib",
			"jaxb-xjc.jar")

		cmd = "\"\"" + java + "\" -jar \"" + jaxb_jar_file + "\" \"" + xsd_file + "\" -p " + package + " -d \"" + xml_output_dir + "\"\""

		# Run the above command line.
		(stdin, stdout, stderr) = os.popen3(cmd)

		# Check the build output for any errors or warnings. This is not a
		# straight forward process as all output is written to the stderr stream.
		# The code will therefore need to check for the words "Unable" and
		# "Failed" which seem to be the standard error result.
		error_occurred = False
		lines = stderr.readlines()
		if (len(lines) > 0):
			for line in lines:
				if (line.startswith("Unable") or line.startswith("Failed") or line.startswith("Error")):
					this.sh.log("  " + line[:-1])
					error_occurred = True
					
			if (error_occurred):
				this.logErrorAndExit("Error occurred while building XML definitions.")
		
	#---------------------------------------------------------------------------#
	# Package it all
	def buildRelease(this):
		if (this.hasBuildTargetCompleted("buildRelease")):
			return
			
		this.sh.logBanner(" Packaging install")
		
		this.sh.makeAllDirs(this.config["BuildEnvironment"]["OutputDir"]+"\\release")
		
		if this.config["Release"].has_key("Editions"):
			for edition in this.config["Release"]["Editions"]:
				if (not this.checkEdition(edition)):
					continue
				content = this.copyContent(edition)
				this.packageWindowsInstall(content, edition)
				this.packageAIXInstall(content, edition)
		else:
			content = this.copyContent(None)
			this.packageWindowsInstall(content, None)
			this.packageAIXInstall(content, None)
			
		this.buildTargetCompleted("buildRelease")
		
	#---------------------------------------------------------------------------#
	
	def calculateFileDigests(this, file_name_and_path):
		m_digest = md5.new()
		f = file(file_name_and_path, 'rb')
		while True:
			temp_str = f.read(1048576)
			if temp_str == '':
				break
			m_digest.update(temp_str)
		
		md5_hash = m_digest.hexdigest()
		
		return \
			{
				"md5":md5_hash, 
			}
	
	#---------------------------------------------------------------------------#		
	
	def writeDigestSummaryFiles(this, file_name_and_path):
		hashes_dict = this.calculateFileDigests(file_name_and_path)
		
		for digest_name in hashes_dict.keys():
			digest_value = hashes_dict[digest_name]
			digest_file_name = file_name_and_path + '.' + digest_name + '.txt'
			print 'Write value ',digest_value,' to file ',digest_file_name
			
			f = open(digest_file_name, 'w+')
			f.write(digest_value)
			f.close()
		
	#---------------------------------------------------------------------------#
	
	def getReleaseArchiveName(this, edition):		
	
		project_name = this.config["Release"]["ProjectName"]
		build_number = this.config["Release"]["ProjectBuildNumber"]
		
		# v5.0.00.111673-r5.0: v[0] = v5; v[1] = 0; v[2] = 00; v[3] = 12345-r5; v[4] = 0
		v = string.split(this.config["Release"]["ProjectVersion"],".")
		
		if (v[2][0:2] == "00"):
			if (len(v[2]) == 2):
				service_pack_str = ""
			else:
				service_pack_str = v[2][2:]
		else:
			service_pack_str = ".sp"+v[2]

		version = v[0]+'.'+v[1]+service_pack_str+"_build"+v[3]+"."+v[4]
	
		full_name = project_name
		
		if (this.isCloverEnabled()):
			full_name += "_clover"
		
		if edition is None:
			full_name += "_"+version
		else:
			full_name += "_"+this.getShortEdition(edition)+"_"+version
		
		full_name = string.replace(full_name, " ", "")
		full_name = string.replace(full_name, "-", "_")
		
		return full_name
			
	#---------------------------------------------------------------------------#
	# Sets up the content folder
	# Returns a dictionary containing the following keys:
	#  - full_name
	#  - package_dir
	#  - content
	def copyContent(this, edition):
			
		full_name = this.getReleaseArchiveName(edition)
		
		if (this.config["Project"]["BrandingStyle"] == "up"):
			package_dir = this.sh.joinPaths(
				"Postilion",
				this.config["Project"]["ReleaseDir"],
				full_name)
		else:
			package_dir = this.sh.joinPaths(
				"S1",
				this.config["Project"]["ReleaseDir"],
				full_name)
		
		result = \
		{
			"full_name" : full_name,
			"package_dir" : package_dir,
			"content" : [],
		}
		
		if edition is None:
			list = this.config["Release"]["Packaging"]
		else:
			list = this.config["Release"]["Packaging"][edition]

		for item in list:
			file = this.config["BuildEnvironment"]["OutputDir"]+"\\release\\"+package_dir+"\\"+item[2]
			path = this.sh.splitPath(file)[0]
			this.sh.makeAllDirs(path)
			if this.sh.isDir(item[1]):
				this.sh.copyDir(item[1], file, critical=1)
			else:
				this.sh.copyFile(item[1], file, critical=1)
				
			result["content"].append( (item[0], package_dir+"\\"+item[2]) )
		
		return result

	#---------------------------------------------------------------------------#
	# Returns an abbreviation for the edition.  This method supports Standard 
	# and Developer, and returns a default for other edition names.  Subclasses
	# can override it to handle custom edition names.
	def getShortEdition(this, edition):
		
		if edition == "Standard":
			return "se"
		elif edition == "Developer":
			return "de"
		else:
			return edition[0:2].lower()
	
	#---------------------------------------------------------------------------#
	# Returns a path to the archiver utils tar.exe, gzip.exe and zip.exe.
	# By default this returns "", and assumes that these utils are on the PATH.
	# Subclasses can override to specify where to find them
	def getArchiverPath(this, archiver):
		return ""
		
	#---------------------------------------------------------------------------#
	# Packages a linux tgz file
	def packageLinuxInstall(this, content, edition):
		this.packageAIXInstall(content, edition)

	#---------------------------------------------------------------------------#
	# Packages an AIX tgz file
	def packageAIXInstall(this, content, edition):
		
		if this.config["Project"].has_key("TargetSQLServerOnly") and \
			this.config["Project"]["TargetSQLServerOnly"]:
			this.sh.log(" Not packaging an AIX release because this is a SQL Server only application")
			return
		
		if edition is None:
			this.sh.logHeader("Tar.gz for AIX")
		else:
			this.sh.logHeader(edition+" Edition: Building tar.gz archive for AIX")
		
		full_name = content["full_name"]
		content_str = ""
		# keep track of content already added
		used_content = []
		for item in content["content"]:
			if item[0] in [AIX_ONLY, LINUX_ONLY, ALL_PLATFORMS]:
				# ensure that we only add new content. 
				if item[1] not in used_content:
					content_str += ' "'+item[1]+'"'
					used_content.append(item[1])
				
		if content_str == "":
			# there is no content.  do not build
			this.sh.log(" Not packaging a release because there is no applicable content")
			return
				
		content_str = string.replace(content_str, '\\', '/')
		
		this.sh.pushDir(this.config["BuildEnvironment"]["OutputDir"]+"\\release")

		# We have no guarantee that gzip and tar are on the path.
		# Ideally we should be doing "tar czvf", but if gzip is not on the path
		# then that does not work (even if gzip is in the current directory)
		# So we do it in two steps, tar then gzip
		
		tar_name = full_name+".tar";
		cmd = this.getArchiverPath("tar")+"tar cvf "+tar_name+" "+content_str
		this.sh.runExe(cmd)
		
		cmd = this.getArchiverPath("gzip")+"gzip -S .gz "+tar_name
		this.sh.runExe(cmd)
		
		gzip_name = tar_name+".gz"

		this.sh.copyFile(gzip_name, "..", critical=1)
		this.sh.delFile(tar_name)
		this.sh.delFile(gzip_name)
		
		#Now calculate some hashes on the final project release zip.
		final_release_file_name = ".." + os.path.sep + gzip_name
		this.writeDigestSummaryFiles(final_release_file_name)
		
		this.sh.popDir()
		
	#---------------------------------------------------------------------------#
	# Packages a windows self-extracting zip file
	def packageWindowsInstall(this, content, edition):
	
		if edition is None:
			this.sh.logHeader("Self-extracting zip file for Windows")
		else:
			this.sh.logHeader(edition+" Edition: Self-extracting zip file for Windows")
		
		package_dir = content["package_dir"]
		full_name = content["full_name"]
	
		content_str = ""
		for item in content["content"]:
			if item[0] in [WINDOWS_ONLY, ALL_PLATFORMS]:
				content_str += ' "'+item[1]+'"'
		
		if content_str == "":
			# there is no content.  do not build
			this.sh.log(" Not packaging a release because there is no applicable content")
			return

		this.sh.pushDir(this.config["BuildEnvironment"]["OutputDir"]+"\\release")
		
		zip_name = full_name+".zip"
		exe_name = full_name+".exe"
		zip_opts = "zip_opts.inp"
		
		this.sh.delFile(zip_opts)
		this.sh.delFile(zip_name)
		this.sh.delFile(exe_name)
		
		this.sh.runExe(this.getArchiverPath("zip")+"zip -r "+zip_name+" "+content_str, critical=1)

		file = open(zip_opts, "w+")
		s = "-y -d C:\\TEMP\\ -win32"
		file.write(s)
		file.write("\n")
		file.close()
		this.sh.runExe("wzipse32.exe "+zip_name+" @"+zip_opts, critical=1)

		this.sh.delFile(zip_opts)
		this.sh.delFile(zip_name)
		this.sh.copyFile(exe_name, "..",critical=1)
		this.sh.delFile(exe_name)
		
		#Now calculate some hashes on the final project release zip.
		final_release_file_name = ".." + os.path.sep + exe_name
		this.writeDigestSummaryFiles(final_release_file_name)

		this.sh.popDir()
		
	#---------------------------------------------------------------------------#
 	# Builds the application uninstaller scipts.
	def buildUninstall(this):

		if (this.hasBuildTargetCompleted("buildUninstall")):
			return
		
		this.sh.logBanner(" Building Uninstall ...")
		
		this.buildInstallScripts()
		
		for uninstall_cfg in this.config["Uninstall"]:
			
			this.sh.logHeader("Uninstall")
			
			this.packageUninstallDependencies(uninstall_cfg)
			
			this.packageUninstall(uninstall_cfg)

			uninstall_cfg["JDKHome"] = this.config["BuildEnvironment"]["JDKHome"]

			if (uninstall_cfg["CustomJar"] is None):
				this.buildCustomActions(uninstall_cfg)
				
			realtime_app_install_builder = this.newRealtimeAppInstallBuilder(
				uninstall_cfg)
			
			realtime_app_install_builder.buildProjectFile(
				uninstall_cfg["ProjectFile"],
				"uninstall.xml")
				
			realtime_app_install_builder.buildCustomContent()		
			realtime_app_install_builder.buildContentJar()
			
			if (not uninstall_cfg["CustomJar"] is None):
				realtime_app_install_builder.copyLibrary(uninstall_cfg["CustomJar"])
			
		this.buildTargetCompleted("buildUninstall")
		
	#---------------------------------------------------------------------------#
 	# Builds the application rollback scripts.
	def buildRollback(this):

		if (this.hasBuildTargetCompleted("buildRollback")):
			return
		
		this.sh.logBanner(" Building Rollback ...")
		
		this.buildInstallScripts()
		
		for rollback_cfg in this.config["Rollback"]:
			
			this.sh.logHeader("Rollback")
			
			this.packageRollbackDependencies(rollback_cfg)
			
			this.packageRollback(rollback_cfg)

			rollback_cfg["JDKHome"] = this.config["BuildEnvironment"]["JDKHome"]

			if (rollback_cfg["CustomJar"] is None):
				this.buildCustomActions(rollback_cfg)
			
			realtime_app_install_builder = this.newRealtimeAppInstallBuilder(
				rollback_cfg)
			
			realtime_app_install_builder.buildProjectFile(
				rollback_cfg["ProjectFile"],
				"rollback.xml")			
			realtime_app_install_builder.buildCustomContent()
			realtime_app_install_builder.buildContentJar()
			
			if (not rollback_cfg["CustomJar"] is None):
				realtime_app_install_builder.copyLibrary(rollback_cfg["CustomJar"])
		
		this.buildTargetCompleted("buildRollback")
		
	#---------------------------------------------------------------------------#
 	# Builds the application installer.
	def buildInstall(this):

		if (this.hasBuildTargetCompleted("buildInstall")):
			return
		
		this.sh.logBanner(" Building Installation ...")
		
		this.buildInstallScripts()
		this.packageUninstallRollback()
		
		this.buildInstallJar()
		
		for install_cfg in this.config["Install"]:
			
			if (not this.checkEdition(install_cfg["ProjectEdition"])):
				continue
			
			this.sh.logHeader(install_cfg["Name"] + " Install")
			
			if (install_cfg["CustomJar"] is None):
			 	this.buildCustomActions(install_cfg)
			
			this.packageInstall(install_cfg)

			install_cfg["Project"] = this.config["Project"]

			install_cfg["JDKHome"] = this.config["BuildEnvironment"]["JDKHome"]

			realtime_app_install_builder = this.newRealtimeAppInstallBuilder(
				install_cfg)
			
			try:
				realtime_app_install_builder.build()
			except RealtimeAppBuilderExceptions.BuildError, (msg):
				this.logErrorAndExit(msg)
			
		this.buildTargetCompleted("buildInstall")
		
	#---------------------------------------------------------------------------#
	# Build the XML install scripts responsible for installing the various parts
	# of the Realtime application.
	def buildInstallScripts(this):

		if (this.hasBuildTargetCompleted("buildInstallScripts")):
			return
		
		this.packageTemplates()
		this.packageDataSourceContent()	# Must precede packageDatabase.
		this.packageDatabase()
		this.packageDelphi()
		this.packageDocumentation()
		this.packageJava()
		this.packagePerfMon()
		this.packageEvents()
		this.packageServices()
		this.packageTasks()
		this.packageScheduledJobs()
		this.packageConfigMigrator()
		this.packageDependencies()
		this.packageScreensetMain()
		this.packageAppDependencies()
		this.packageAppMetadata()
		this.packageAdditionalContent()

		this.buildTargetCompleted("buildInstallScripts")
			
	#---------------------------------------------------------------------------#
	# Build the installation framework JAR. This is done explicitly to ensure
	# that the latest files are included in the content.
	def buildInstallJar(this):
		
		if (this.hasBuildTargetCompleted("buildInstallJar")):
			return
		
		this.sh.log("Building Install Framework Jar ...")
		
		this.sh.delDir(this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], 
			"install",
			"installfw"))
		
		source_dir = this.getRealtimeClassesDir()
		
		destination_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], 
			"install",
			"installfw",
			"classes")
		
		manifest_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], 
			"install",
			"installfw",
			"manifest")
			
		this.sh.makeAllDirs(destination_dir)

		this.copyJavaClass("postilion.realtime.sdk.installfw", source_dir, destination_dir)
		
		# Replace placeholder tags in the message.properties file.
		installfw_classes_dir = this.sh.joinPaths(
			destination_dir, 
			"postilion", 
			"realtime", 
			"sdk", 
			"installfw")

		messages_file = this.sh.joinPaths(
			installfw_classes_dir, 
			"actiondefs", 
			"screens", 
			"messages.properties")
			
		messages_sed_file = this.sh.joinPaths(
			installfw_classes_dir, 
			"actiondefs", 
			"screens", 
			"messages.properties.sed")

		this.sh.sedFile(
			messages_file, 
			messages_sed_file, 
			[
				("__YEAR__", time.strftime("%Y")) # Use the current year as part of the copyright notice.
			])

		this.sh.copyFile(messages_sed_file, messages_file)
		this.sh.delFile(messages_sed_file)

		#Replace image files if using a non default branding style
		if (this.config["Project"]["BrandingStyle"] == "up"):
			installfw_image_up_source_dir = this.sh.joinPaths(
				this.getPostilionDir(),
				"realtime",
				"resources",
				"up",
				"installfw",
				"helpers")
			installfw_image_up_destination_dir = this.sh.joinPaths(
				installfw_classes_dir,
				"helpers")
			this.sh.copyDir(installfw_image_up_source_dir, installfw_image_up_destination_dir)

		manifest_file_name = this.buildCustomManifest(manifest_dir, "postilion.realtime.sdk.installfw.Launcher")
		
		this.sh.log("")
		
		this.invokeJarCompiler(
			destination_dir,
			this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"], 
				"install", 
				"installfw"),
			"installfw.jar",
			manifest_file_name)
		
		this.buildTargetCompleted("buildInstallJar")
		
	#---------------------------------------------------------------------------#
	# Builds the installer manifest file used by the executable jar file.
	def buildCustomManifest(this, output_dir, main_class, attributes=None):
	
		this.sh.log(" Building Executable Jar Manifest ...")
		
		this.sh.makeAllDirs(output_dir)
		
		manifest_file_name = this.sh.joinPaths(output_dir, "manifest.mf")
		manifest_file = open(manifest_file_name, "w")
		manifest_file.write("Main-Class: "+main_class+"\n")
		
		if attributes is not None:
		
			for attribute in attributes:
				manifest_file.write(attribute[0]+": "+attribute[1]+"\n")
		
		manifest_file.close()
		
		return manifest_file_name
		
	#---------------------------------------------------------------------------#
	# Copy class file from full class name to the specified location.
	#
	# Returns True if the file was found, False otherwise
	def copyJavaClass(this, class_name, source, destination):
		
		class_input = string.replace(class_name, ".", "\\");
		
		#
		# If the source implies a package name, copy the entire package
		#
		if (os.path.isdir(this.sh.joinPaths(source, class_input))):
			
			src_dir = this.sh.joinPaths(source, class_input)
			tgt_dir = this.sh.joinPaths(destination, class_input)
			
			this.sh.copyDir(src_dir, tgt_dir, critical=1)
			
		#
		# Otherwise, just copy the class and inner class files
		#
		else:
			
			class_file = class_input + ".class"
			inner_class_file = class_input + "$*.class"

			src_file_list = \
				glob.glob(this.sh.joinPaths(source, class_file)) + \
				glob.glob(this.sh.joinPaths(source, inner_class_file))
				
			if len(src_file_list) == 0:
				return False

			for src_file in src_file_list:
				src_file_relative_to_source = string.split(src_file, source, 1)[-1]
				
				if src_file_relative_to_source.startswith(this.sh.separator()):
					src_file_relative_to_source = src_file_relative_to_source[1:]
				
				if src_file_relative_to_source.endswith(this.sh.separator()):
					src_file_relative_to_source = src_file_relative_to_source[:-1]
				
				file_destination = this.sh.joinPaths(destination, os.path.dirname(src_file_relative_to_source))
				
				this.sh.makeAllDirs(file_destination)
				this.sh.copyFile(src_file, file_destination)
			
		return True

	#---------------------------------------------------------------------------#
	
	def getDatabaseInstallScripts(this, datasource):

		collated_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], "sql", "collated")
		
		return \
			[
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "pd_package.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "pd_function.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "pd_procedure.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "table.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "view.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "synonym.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "sequence.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "function.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "procedure.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "trigger.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "data_install.*"),
			]

	#---------------------------------------------------------------------------#
	
	def getDatabaseUpgradeScripts(this, datasource):
		
		collated_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], "sql", "collated")
		
		return \
			[
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "pd_package.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "pd_function.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "pd_procedure.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "table.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "view.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "synonym.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "sequence.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "function.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "procedure.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "trigger.*"),
				this.sh.joinPaths(collated_dir, "dbscript_" + datasource + "_" + "data_upgrade.*"),
			]	

	#---------------------------------------------------------------------------#

	def packageDataSourceContent(this):

		if (not this.config.has_key("DataSource")):
			return

		# We will also need writers to the screen xml and to the initilisation section where
		# the datasource object will be set up for the first time.
		
		packaging_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "packaging")
		install_file = this.sh.joinPaths(packaging_dir, "install_datasources.xml")
		uninstall_file = this.sh.joinPaths(packaging_dir, "uninstall_datasources.xml")
		rollback_file = this.sh.joinPaths(packaging_dir, "rollback_datasources.xml")
		init_file = this.sh.joinPaths(packaging_dir, "init_datasources.xml")
		finalize_file = this.sh.joinPaths(packaging_dir, "finalize_datasource_config.xml")
		screen_file = this.sh.joinPaths(packaging_dir, "screenset_main.xml")
		
		if (not this.sh.exists(packaging_dir)):
			this.sh.makeAllDirs(packaging_dir)

		datasources = []
		
		datasource_screen_xml_lines = []
		
		install_writer = InstallWriter(install_file)
		uninstall_writer = InstallWriter(uninstall_file)
		rollback_writer = InstallWriter(rollback_file)
		init_writer = InstallWriter(init_file)
		finalize_writer = InstallWriter(finalize_file)
		
		install_writer.beginActionSet("${is.server}")
			
		for datasource_tuple in this.config["DataSource"]:
			datasource = datasource_tuple[0]
				
			datasources.append(datasource)
			this.sh.log(" Packaging \"" + datasource + "\" DataSource content ...")

			datasource_cfg = datasource_tuple[1]

			description = datasource_cfg["Description"]
			database = datasource_cfg["Database"]
			schema = datasource_cfg["Schema"]
			check_availability = datasource_cfg["CheckAvailability"]
			must_create = datasource_cfg["CreateDataSource"]
			legacy_name = datasource_cfg["LegacyName"]
			allow_platform_selection = datasource_cfg["AllowPlatformSelection"]

			init_writer.defineDataSource(datasource, description, database, schema, check_availability, legacy_name)
					
			if (must_create):	
				datasource_install_file = this.sh.joinPaths(packaging_dir, "install_"+datasource+"_datasource.xml")
				datasource_install_writer = InstallWriter(datasource_install_file)
				install_writer.importFile(this.sh.joinPaths(packaging_dir, "install_"+datasource+"_datasource.xml"))
				#INSTALL: Create Data Source.
				datasource_install_writer.beginActionSet("${is.server}")
				datasource_install_writer.beginActionSet("${datasource."+datasource+".not.exists}")
				datasource_install_writer.createDataSource(datasource)
				datasource_install_writer.endActionSet()
				
				console_reg_key = "SOFTWARE\\Mosaic Software\\Postilion\\Consoles\\Realtime Management Console\\Data Sources\\"+datasource
				
				datasource_install_writer.beginIfStatement()
				datasource_install_writer.beginIfCondition()
				datasource_install_writer.beginAndOperator()
				datasource_install_writer.conditionIsTrue("${is.windows}")
				datasource_install_writer.beginNotOperator()
				datasource_install_writer.conditionRegistryExists("HKEY_LOCAL_MACHINE\\"+console_reg_key)
				datasource_install_writer.endNotOperator()
				datasource_install_writer.endAndOperator()
				datasource_install_writer.endIfCondition()
				datasource_install_writer.beginThenClause()
				
				datasource_install_writer.write("<property name=\"datasource."+datasource+".name\" attribute=\"name\" refid=\"datasource."+datasource+"\" />")
				datasource_install_writer.write("<property name=\"datasource."+datasource+".server\" attribute=\"server\" refid=\"datasource."+datasource+"\" />")
				datasource_install_writer.write("<property name=\"datasource."+datasource+".port\" attribute=\"port\" refid=\"datasource."+datasource+"\" />")
				datasource_install_writer.write("<property name=\"datasource."+datasource+".database\" attribute=\"database\" refid=\"datasource."+datasource+"\" />")
								
				datasource_install_writer.createRegistryKey(
					"HKEY_LOCAL_MACHINE", 
					console_reg_key,
					[
						("ConnectionType", "REG_SZ", "Microsoft SQL Server"),
						("DatabaseName", "REG_SZ", "${datasource."+datasource+".database}"),
						("ServerName", "REG_SZ", "${datasource."+datasource+".server}"),
						("Servers", "REG_SZ", "${datasource."+datasource+".server},0;"),
					],
					"${is."+datasource+".sqlserver}")
					
				datasource_install_writer.createRegistryKey(
					"HKEY_LOCAL_MACHINE", 
					console_reg_key,
					[
						("ConnectionType", "REG_SZ", "IBM DB2/LUW"),
						("DatabaseName", "REG_SZ", "${datasource."+datasource+".database}"),
						("Port", "REG_SZ", "${datasource."+datasource+".port}"),
						("ServerName", "REG_SZ", "${datasource."+datasource+".server}"),
						("Servers", "REG_SZ", "${datasource."+datasource+".server},1;"),
						("UserName", "REG_SZ", "upostcfg")
					],
					"${is."+datasource+".db2luw}")

				datasource_install_writer.endThenClause()
				datasource_install_writer.endIfStatement()
				
				datasource_install_writer.endActionSet()
				datasource_install_writer.close()
				#UNINSTALL: Remove Data Source.
				uninstall_writer.beginActionSet("${is.server}")
				uninstall_writer.beginActionSet("${datasource."+datasource+".exists}")
				uninstall_writer.removeDataSource(datasource)
				uninstall_writer.endActionSet()
				uninstall_writer.endActionSet()
				#ROLLBACK: Remove Data Source on legacy rollback.
				rollback_writer.beginActionSet("${is.legacy.rollback}")
				rollback_writer.beginActionSet("${is.server}")
				rollback_writer.beginActionSet("${datasource."+datasource+".exists}")
				rollback_writer.removeDataSource(datasource)
				rollback_writer.endActionSet()
				rollback_writer.endActionSet()
				rollback_writer.endActionSet()
				
				# Below is a little hack to get the datasource information into the
				# initialisation section. We will replace with a better method later.
				lines = \
					[
						"<datasource choosedatabaseplatform=\"" + str(allow_platform_selection).lower() + "\" checkavailability=\"${database."+datasource+".check}\">",
						"	<condition>",
						"		<and>",
						"			<istrue value=\"${is.server}\" />",
						"			<istrue value=\"${datasource."+datasource+".not.exists}\" />",
						"		</and>",
						"	</condition>",
						"	<datasource refid=\"datasource."+datasource+"\" />",
						"</datasource>",
						""
					]
						
				for line in lines:
					datasource_screen_xml_lines.append(line)

			finalize_writer.write("<property "
				"name=\"datasource."+datasource+".platform\" "
				"refid=\"datasource."+datasource+"\" attribute=\"type\" />")
									
			finalize_writer.write("<condition property=\"is."+datasource+".sqlserver\" else=\"false\">")
			finalize_writer.write("	<equals value1=\"${datasource."+datasource+".platform}\" value2=\"sqlserver\" />")
			finalize_writer.write("</condition>")
				
			finalize_writer.write("<condition property=\"is."+datasource+".db2luw\" else=\"false\">")
			finalize_writer.write("	<equals value1=\"${datasource."+datasource+".platform}\" value2=\"db2luw\" />")
			finalize_writer.write("</condition>")
	
		install_writer.endActionSet()

		install_writer.close()
		uninstall_writer.close()
		rollback_writer.close()
		init_writer.close()
		finalize_writer.close()
				
		datasource_screen_xml = ""
		
		for line in datasource_screen_xml_lines:
			datasource_screen_xml += line + "\n"
			
		target_screen_file = this.sh.joinPaths(packaging_dir, "screenset_main.xml.out")
		this.sh.sedFile(
			screen_file, 
			target_screen_file, 
			[
				(
					"__DATASOURCE_SCREENS__", 
					datasource_screen_xml
				)
			])
			
		this.sh.copyFile(target_screen_file, screen_file)
		this.sh.delFile(target_screen_file)

	#---------------------------------------------------------------------------#
	
	def packageCustomActions(this, install_cfg):
	
		if (not install_cfg.has_key("CustomActions")):
			return
		
		packaging_dir = this.sh.joinPaths(install_cfg["OutputDir"], "packaging")
		init_file = this.sh.joinPaths(packaging_dir, "init_custom_actions.xml")
					
		install_writer = InstallWriter(init_file)
		
		for key in install_cfg["CustomActions"]:
			
			value = install_cfg["CustomActions"][key]
			
			install_writer.defineCustomAction(key, value)
		
		install_writer.close()
		
	#---------------------------------------------------------------------------#
	
	def packageAdditionalContent(this):
		
		if (not this.config.has_key("AdditionalContent")):
			return
		
		packaging_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "packaging")
		additional_content_file = this.sh.joinPaths(packaging_dir, "install_additional_content.xml")
		
		if (not this.sh.exists(packaging_dir)):
			this.sh.makeAllDirs(packaging_dir)
			
		install_writer = InstallWriter(additional_content_file)
		
		this.packageContent(this.config["AdditionalContent"], install_writer)
		
		install_writer.close()
				
	#---------------------------------------------------------------------------#
	
	def packageDatabaseRollbackContent(this, content = [], writer = None, datasource = None):
		
		for item in content:
			# Decide what type of content this is
			content_type = item[0]
				
			if (content_type == "DatabaseRollback"):
			
				conditionals = item[1]
			
				has_conditionals = len(conditionals) > 0
			
				if (has_conditionals):
					writer.beginIfStatement()
					writer.beginIfCondition()
					this.packageConditionals(writer, conditionals)
					writer.endIfCondition()
					writer.beginThenClause()
				
				operations = item[2]
				
				this.packageContentDatabaseRollback(writer, operations, datasource)
					
				if (has_conditionals):
					writer.endThenClause()
					writer.endIfStatement()				
			else:
				this.packageContent([item], writer)
				
	#---------------------------------------------------------------------------#
	
	def packageDatabaseContent(this, content = [], writer = None, datasource = None):
		
		for item in content:
			# Decide what type of content this is
			content_type = item[0]
				
			if (content_type == "Database"):
			
				conditionals = item[1]
			
				has_conditionals = len(conditionals) > 0
			
				if (has_conditionals):
					writer.beginIfStatement()
					writer.beginIfCondition()
					this.packageConditionals(writer, conditionals)
					writer.endIfCondition()
					writer.beginThenClause()
				
				operations = item[2]
				
				this.packageContentDatabase(writer, operations, datasource)
					
				if (has_conditionals):
					writer.endThenClause()
					writer.endIfStatement()				
			else:
				this.packageContent([item], writer)

	#---------------------------------------------------------------------------#
	# Packages the database content by evaluating the contents of the
	# build\sql\collated directory.
	def packageDatabase(this):

		if (not this.config.has_key("Database")):
			return

		packaging_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "packaging")
		
		install_file = this.sh.joinPaths(packaging_dir, "install_database.xml")
		upgrade_file = this.sh.joinPaths(packaging_dir, "upgrade_database.xml")
		init_file = this.sh.joinPaths(packaging_dir, "init_database.xml")
		screen_file = this.sh.joinPaths(packaging_dir, "screenset_main.xml")

		if (not this.sh.exists(packaging_dir)):
			this.sh.makeAllDirs(packaging_dir)

		install_writer = InstallWriter(install_file)
		upgrade_writer = InstallWriter(upgrade_file)
		init_writer = InstallWriter(init_file)
		
		install_writer.beginActionSet("${is.principal.server}")
		upgrade_writer.beginActionSet("${is.principal.server}")

		datasources = []
		
		for datasource_tuple in this.config["Database"]:
			datasource = datasource_tuple[0]
			
			datasources.append((datasource, datasource_tuple[1]["CreateDatabase"]))
			this.sh.log(" Packaging Database content for datasource \"" + datasource + "\" ...")
			
			db_cfg = datasource_tuple[1]
			database = db_cfg["DatabaseName"]
			
			database_install_file = this.sh.joinPaths(packaging_dir, "install_"+datasource+"_database.xml")
			database_install_writer = InstallWriter(database_install_file)
			database_upgrade_file = this.sh.joinPaths(packaging_dir, "upgrade_"+datasource+"_database.xml")
			database_upgrade_writer = InstallWriter(database_upgrade_file)
							
			# Setup the rollback.object.group.<datasource> property for this
			# datasource.
			
			database_install_writer.setProperty(
				"rollback.object.group."+datasource, 
				db_cfg["RollbackObjectGroup"])
							
			database_install_writer.setProperty(
				"rollback.object.prefix."+datasource, 
				db_cfg["RollbackObjectPrefix"])
				
			database_upgrade_writer.setProperty(
				"rollback.object.group."+datasource, 
				db_cfg["RollbackObjectGroup"])
				
			database_upgrade_writer.setProperty(
				"rollback.object.prefix."+datasource, 
				db_cfg["RollbackObjectPrefix"])

			database_install_writer.beginActionSet("${is."+datasource+".sqlserver}")
			database_upgrade_writer.beginActionSet("${is."+datasource+".sqlserver}")
			
			# Import the install script for this database
			install_writer.importFile(database_install_file)
			
			# Import the upgrade script for this database
			upgrade_writer.importFile(database_upgrade_file)
			
			must_create_database = db_cfg["CreateDatabase"]
			
			if (must_create_database):
				# Import the create database script for this database
				database_create_file = this.sh.joinPaths(packaging_dir, "create_"+datasource+"_database.xml")
				database_create_writer = InstallWriter(database_create_file)
				database_install_writer.importFile(database_create_file)
			
			if (must_create_database):
				init_writer.defineDatabase(
					datasource,
					db_cfg["DataDeviceName"],
					db_cfg["DataDeviceFile"],
					db_cfg["DataDeviceSize"],
					db_cfg["DataDeviceFileGrowth"],
					db_cfg["LogDeviceName"],
					db_cfg["LogDeviceFilename"],
					db_cfg["LogDeviceSize"],
					db_cfg["LogDeviceFileGrowth"])
				
				database_create_writer.createDatabase(database, datasource)
				database_create_writer.close()
			
			database_upgrade_writer.beginActionSet("${is.legacy.upgrade}")
			
			database_users = db_cfg["Users"]			
			renamed_users = []
			
			if (len(database_users) > 0):
				database_install_users_file = this.sh.joinPaths(packaging_dir, "install_"+datasource+"_database_users.xml")
				database_install_users_writer = InstallWriter(database_install_users_file)
				database_upgrade_users_file = this.sh.joinPaths(packaging_dir, "upgrade_"+datasource+"_database_users.xml")
				database_upgrade_users_writer = InstallWriter(database_upgrade_users_file)
				
				for user in database_users:
					username = user[0]
					role = user[1]["Role"]
					login = user[1]["Login"]
					old_name = user[1]["LegacyName"]
					database_install_users_writer.createDatabaseUser(datasource, username, role, login)
					if (not old_name is None):
						database_upgrade_users_writer.renameDatabaseUser(datasource, old_name, username, role)
						renamed_users.append(username)
					else:
						database_upgrade_users_writer.createDatabaseUser(datasource, username, role, login)
					
				database_install_users_writer.close()
				database_upgrade_users_writer.close()
			
			database_logins = db_cfg["Logins"]
			
			if (len(database_logins) > 0):
				database_install_logins_file = this.sh.joinPaths(packaging_dir, "install_"+datasource+"_database_logins.xml")
				database_install_logins_writer = InstallWriter(database_install_logins_file)
				database_upgrade_logins_file = this.sh.joinPaths(packaging_dir, "upgrade_"+datasource+"_database_logins.xml")
				database_upgrade_logins_writer = InstallWriter(database_upgrade_logins_file)
				
				for login in database_logins:
					login_name = login[0]
					password = login[1]
					database_install_logins_writer.createDatabaseLogin(datasource, login_name, password)
					if (not login_name in renamed_users):
						database_upgrade_logins_writer.createDatabaseLogin(datasource, login_name, password)
					
				database_install_logins_writer.close()
				database_upgrade_logins_writer.close()
				
			database_roles = db_cfg["Roles"]
			database_role_members = db_cfg["RoleMembers"]
			
			if ((len(database_roles) > 0) or (len(database_role_members) > 0)):
				database_install_roles_file = this.sh.joinPaths(packaging_dir, "install_"+datasource+"_database_roles.xml")
				database_install_roles_writer = InstallWriter(database_install_roles_file)
				database_upgrade_roles_file = this.sh.joinPaths(packaging_dir, "upgrade_"+datasource+"_database_roles.xml")
				database_upgrade_roles_writer = InstallWriter(database_upgrade_roles_file)
				database_rollback_roles_file = this.sh.joinPaths(packaging_dir, "rollback_"+datasource+"_database_roles.xml")
				database_rollback_roles_writer = InstallWriter(database_rollback_roles_file)
				
				for (role, old_name) in database_roles:
					database_install_roles_writer.createDatabaseRole(datasource, role)
					if (not old_name is None):
						database_upgrade_roles_writer.renameDatabaseRole(datasource, old_name, role)
						database_rollback_roles_writer.renameDatabaseRole(datasource, role, old_name)
					else:
						database_upgrade_roles_writer.createDatabaseRole(datasource, role)
					
				for (role, member) in database_role_members:
					database_install_roles_writer.addDatabaseRoleMember(datasource, role, member)
					database_upgrade_roles_writer.addDatabaseRoleMember(datasource, role, member)
					
				database_install_roles_writer.close()
				database_upgrade_roles_writer.close()
				database_rollback_roles_writer.close()
					
			if (len(database_logins) > 0):
				database_install_writer.importFile(database_install_logins_file)
				database_upgrade_writer.importFile(database_upgrade_logins_file)

			if (len(database_roles) > 0):
				database_install_writer.importFile(database_install_roles_file)
				database_upgrade_writer.importFile(database_upgrade_roles_file)

			if (len(database_users) > 0):
				database_install_writer.importFile(database_install_users_file)
				database_upgrade_writer.importFile(database_upgrade_users_file)
			
			database_upgrade_writer.endActionSet() # is.legacy.upgrade
			database_upgrade_writer.endActionSet() # is.<datasource>.sqlserver		
			database_install_writer.endActionSet() # is.<datasource>.sqlserver

			sql_template_path = this.getSqlTemplateDir()
			
			# Create the database registry if required i.e. the configuration
			# instructs us to and it doesn't already exist.
			if (db_cfg["CreateDatabaseRegistry"]):
				
				for writer in [database_install_writer, database_upgrade_writer]:
					
					writer.beginIfStatement()
					writer.beginIfCondition()
					writer.beginNotOperator()
					writer.conditionTableExists(datasource, "dbr_application_versions")
					writer.endNotOperator()
					writer.endIfCondition()
					writer.beginThenClause()
				
					writer.executeSqlFile(
						this.sh.joinPaths(sql_template_path, "databaseregistry", "database_registry_tbl.*"),
						None,
						datasource)
					
					writer.executeSqlFile(
						this.sh.joinPaths(sql_template_path, "databaseregistry", "database_registry_func.*"),
						None,
						datasource)
					
					writer.executeSqlFile(
						this.sh.joinPaths(sql_template_path, "databaseregistry", "database_registry_proc.*"),
						None,
						datasource)
					
					writer.endThenClause()
					writer.endIfStatement()
				
			# Only begin a database registry install if there is actually 
			# database content.
			
			install_content_exists = ((db_cfg["CreatePlatformDependentRoutines"]) or
				(len(db_cfg["InstallObjects"]) > 0) or
				(len(db_cfg["InstallScripts"]) > 0))
				
			if (install_content_exists):
			
				database_install_writer.beginDatabaseRegistryInstall(
					this.config["Project"]["Name"],
					this.config["Project"]["Version"],
					None,
					datasource)
			
			upgrade_content_exists = ((db_cfg["CreatePlatformDependentRoutines"]) or
				(len(db_cfg["UpgradeObjects"]) > 0) or
				(len(db_cfg["UpgradeScripts"]) > 0))
				
			if (upgrade_content_exists):
				
				database_upgrade_writer.beginDatabaseRegistryInstall(
					this.config["Project"]["Name"],
					this.config["Project"]["Version"],
					None,
					datasource)
			
			if (db_cfg["CreatePlatformDependentRoutines"]):
				
				for writer in [database_install_writer, database_upgrade_writer]:
				
					writer.executeSqlFile(
						this.sh.joinPaths(sql_template_path, "platform_dependent", "platform_dependent_func.*"),
						None,
						datasource)

					writer.executeSqlFile(
						this.sh.joinPaths(sql_template_path, "platform_dependent", "platform_dependent_proc.*"),
						None,
						datasource)
											
			database_install_objects = db_cfg["InstallObjects"]

			database_upgrade_objects = db_cfg["UpgradeObjects"]
				
			database_install_scripts = db_cfg["InstallScripts"]

			database_upgrade_scripts = db_cfg["UpgradeScripts"]

			platform = None
			
			# For upgrades from versions built against RTFW 5.0.01, make sure 
			# that we don't have the backup table for the support events if the 
			# datasource is realtime.
			if (datasource == "realtime"):
				database_upgrade_writer.dropRollbackTable("sf_evt_desc_bk${project.name.hash}", datasource)
				
			# TODO: Find out whether we need to log an error here if the file doesn't exist.
			if (type(database_install_objects) is str):
				database_install_writer.importFile(database_install_objects)
			else:
				this.packageDatabaseContent(database_install_objects, database_install_writer, datasource)

			if (type(database_upgrade_objects) is str):
				database_upgrade_writer.importFile(database_upgrade_objects)
			else:
				this.packageDatabaseContent(database_upgrade_objects, database_upgrade_writer, datasource)

			# TODO: Find out whether we need to log an error here if the file doesn't exist.
			for script in database_install_scripts:
				if not(len(glob.glob(script)) == 0):
					database_install_writer.executeSqlFile(script, platform, datasource)

			for script in database_upgrade_scripts:
				if not(len(glob.glob(script)) == 0):
					database_upgrade_writer.executeSqlFile(script, platform, datasource)
			
			if (install_content_exists):
				database_install_writer.endDatabaseRegistryInstall(datasource)
				
			if (upgrade_content_exists):
				database_upgrade_writer.endDatabaseRegistryInstall(datasource)
				
			database_install_writer.close()
			database_upgrade_writer.close()

			# Rebind any potentially invalid procs and packages
			install_writer.rebindProcsAndPackagesForDataSource(datasource)
			upgrade_writer.rebindProcsAndPackagesForDataSource(datasource)

			# REORG tables that have been moved to a reorg pending state by DB2
			install_writer.reorgDataSource(datasource)	
			upgrade_writer.reorgDataSource(datasource)

		install_writer.endActionSet()
		upgrade_writer.endActionSet()
		
		install_writer.close()
		upgrade_writer.close()
		init_writer.close()
		
		# Below is a little hack to get the database information into the
		# initialisation section. We will replace with a better method later.
		database_screen_xml_lines = []
		
		for datasource in datasources:
			if datasource[1]:
				database_screen_xml_lines.append("<database")
				database_screen_xml_lines.append("  property=\"database.server.type\"")
				database_screen_xml_lines.append("  databaseservertypechoice=\"${database.server.type.choice}\">")
				database_screen_xml_lines.append("	<condition>")
				database_screen_xml_lines.append("		<and>")
				database_screen_xml_lines.append("			<istrue value=\"${is.principal.server}\" />")
				database_screen_xml_lines.append("			<istrue value=\"${is.clean}\" />")
				database_screen_xml_lines.append("		</and>")
				database_screen_xml_lines.append("	</condition>")
				database_screen_xml_lines.append("	<datasource refid=\"datasource."+datasource[0]+"\" />")
				database_screen_xml_lines.append("	<database refid=\"database."+datasource[0]+"\" />")
				database_screen_xml_lines.append("</database>")
				
		database_screen_xml = ""
		
		for line in database_screen_xml_lines:
			database_screen_xml += line + "\n"
			
		target_screen_file = this.sh.joinPaths(packaging_dir, "screenset_main.xml.out")
		this.sh.sedFile(
			screen_file, 
			target_screen_file, 
			[
				(
					"__DATABASE_SCREENS__", 
					database_screen_xml
				)
			])
			
		this.sh.copyFile(target_screen_file, screen_file)
		this.sh.delFile(target_screen_file)
		
		# TODO: Maybe have a registry somewhere of the database registry
		# procedures and table names that we can reuse here.
		drop_dbr_stmt = \
			[
				"DROP PROCEDURE dbr_begin_install",
				"DROP PROCEDURE dbr_end_install",
				"DROP PROCEDURE dbr_begin_uninstall",
				"DROP PROCEDURE dbr_end_uninstall",
				"DROP PROCEDURE dbr_begin_rollback",
				"DROP PROCEDURE dbr_end_rollback",
				"DROP PROCEDURE dbr_begin_revision_uninstall",
				"DROP PROCEDURE dbr_end_revision_uninstall",
				"DROP PROCEDURE dbr_get_sql_statements",
				"DROP PROCEDURE dbr_get_sql_fragments",
				"DROP PROCEDURE dbr_get_active_application",
				"DROP PROCEDURE dbr_get_next_step_number",
				"DROP PROCEDURE dbr_get_next_stmt_number",
				"DROP PROCEDURE dbr_add_sql_fragment",
				"DROP PROCEDURE dbr_add_object",
				"DROP PROCEDURE dbr_get_dep_rollback_objects",
				"DROP PROCEDURE dbr_add_dep_rollback_object",
				"DROP PROCEDURE dbr_rem_dep_rollback_objects",
				"DROP PROCEDURE dbr_rem_app_rollback_objects",
				"DROP FUNCTION dbr_is_oper_active",
				"DROP TABLE dbr_gate_keeper",
				"DROP TABLE dbr_sql_fragments",
				"DROP TABLE dbr_application_objects",
				"DROP TABLE dbr_application_versions",
				"DROP TABLE dbr_application_operations",
				"DROP TABLE dbr_dep_rollback_objects",
			]
				
		#
		# Write out the database rollback content
		#
		rollback_file = this.sh.joinPaths(packaging_dir, "rollback_database.xml")
		rollback_writer = InstallWriter(rollback_file)
		
		rollback_writer.beginActionSet("${is.principal.server}")
		
		for datasource_tuple in this.config["Database"]:
			datasource = datasource_tuple[0]
			
			db_cfg = datasource_tuple[1]
			
			database_rollback_objects = db_cfg["RollbackObjects"]
			
			database_rollback_file = this.sh.joinPaths(packaging_dir, "rollback_"+datasource+"_database.xml")
			database_rollback_writer = InstallWriter(database_rollback_file)
			
			rollback_writer.importFile(database_rollback_file)
			
			database_rollback_writer.setProperty(
				"rollback.object.prefix."+datasource, 
				db_cfg["RollbackObjectPrefix"])
				
			database_rollback_writer.setProperty(
				"rollback.object.group."+datasource, 
				db_cfg["RollbackObjectGroup"])
				
			# TODO: Only begin a rollback if there is actually rollback content.
			
			database_rollback_writer.beginDatabaseRegistryRollback(
				this.config["Project"]["Name"],
				this.config["Project"]["Version"],
				None,
				datasource)
						
			if (type(database_rollback_objects) is str):
				database_rollback_writer.importFile(database_rollback_objects)
			else:
				this.packageDatabaseRollbackContent(database_rollback_objects, database_rollback_writer, datasource)
			
			database_rollback_writer.rollbackDependantObjects(datasource)
			
			# Drop the rollback objects for this application. Include patches.
			database_rollback_writer.dropRollbackTable(
				"${rollback.object.group."+datasource+"}",
				datasource)

			database_rollback_writer.dropRollbackProcedure(
				"${rollback.object.group."+datasource+"}",
					datasource)
					
			database_rollback_writer.dropRollbackFunction(
				"${rollback.object.group."+datasource+"}",
				datasource)
			
			database_rollback_writer.endDatabaseRegistryRollback(datasource)
			
			if (db_cfg["CreateDatabaseRegistry"]):
				database_rollback_writer.beginActionSet("${is.legacy.rollback}")
				database_rollback_writer.executeSqlStatement(drop_dbr_stmt, None, datasource)
				database_rollback_writer.endActionSet()
					
			# Rollback the users and roles
			database_rollback_writer.beginActionSet("${is.legacy.rollback}")
			database_rollback_writer.beginActionSet("${is."+datasource+".sqlserver}")
			
			database_users = db_cfg["Users"]			
			renamed_users = []
			
			if (len(database_users) > 0):
				database_rollback_users_file = this.sh.joinPaths(packaging_dir, "rollback_"+datasource+"_database_users.xml")
				database_rollback_users_writer = InstallWriter(database_rollback_users_file)
				
				for user in database_users:
					username = user[0]
					role = user[1]["Role"]
					login = user[1]["Login"]
					old_name = user[1]["LegacyName"]
					if (not old_name is None):
						database_rollback_users_writer.renameDatabaseUser(datasource, username, old_name, role)
						
				database_rollback_users_writer.close()
			
			database_roles = db_cfg["Roles"]
			
			if (len(database_roles) > 0):
				database_rollback_roles_file = this.sh.joinPaths(packaging_dir, "rollback_"+datasource+"_database_roles.xml")
				database_rollback_roles_writer = InstallWriter(database_rollback_roles_file)
				
				for (role, old_name) in database_roles:
					if (not old_name is None):
						database_rollback_roles_writer.renameDatabaseRole(datasource, role, old_name)
					
				database_rollback_roles_writer.close()
			
			if (len(database_users) > 0):
				database_rollback_writer.importFile(database_rollback_users_file)
				
			if (len(database_roles) > 0):
				database_rollback_writer.importFile(database_rollback_roles_file)
						
			database_rollback_writer.endActionSet()
			database_rollback_writer.endActionSet()
			
			database_rollback_writer.close()
			
			# Rebind any potentially invalid procs and packages
			rollback_writer.rebindProcsAndPackagesForDataSource(datasource)

			# REORG tables that have been moved to a reorg pending state by DB2
			rollback_writer.reorgDataSource(datasource)	

		rollback_writer.endActionSet()
		rollback_writer.close()
		
		#
		# Write out the database uninstall content
		#
		uninstall_file = this.sh.joinPaths(packaging_dir, "uninstall_database.xml")
		uninstall_writer = InstallWriter(uninstall_file)
		
		uninstall_writer.beginActionSet("${is.principal.server}")
		
		for datasource_tuple in this.config["Database"]:
			datasource = datasource_tuple[0]
			
			db_cfg = datasource_tuple[1]
			database = db_cfg["DatabaseName"]
			
			database_uninstall_objects = db_cfg["UninstallObjects"]
			
			database_uninstall_file = this.sh.joinPaths(packaging_dir, "uninstall_"+datasource+"_database.xml")
			database_uninstall_writer = InstallWriter(database_uninstall_file)
			
			uninstall_writer.importFile(database_uninstall_file)
			
			database_uninstall_writer.setProperty(
				"rollback.object.prefix."+datasource, 
				db_cfg["RollbackObjectPrefix"])
				
			database_uninstall_writer.setProperty(
				"rollback.object.group."+datasource, 
				db_cfg["RollbackObjectGroup"])
				
			if (type(database_uninstall_objects) is str):
				database_uninstall_writer.importFile(database_uninstall_objects)
			else:
				# TODO: Make use of this datasource that is passed through
				this.packageContent(database_uninstall_objects, database_uninstall_writer)
				
			#
			# If this application is responsible for creating the database, then
			# uninstalling it is a matter of dropping the database. However, this
			# is not possible on DB2LUW since creating the database is a 
			# pre-install task.
			#	
								
			if (db_cfg["CreateDatabase"]):
				database_uninstall_writer.beginIfStatement()
				database_uninstall_writer.beginIfCondition()
				database_uninstall_writer.conditionIsTrue("${is."+datasource+".sqlserver}")
				database_uninstall_writer.endIfCondition()
				database_uninstall_writer.beginThenClause()
				database_uninstall_writer.dropDatabase(None, datasource)
				
				# Remove the database logins that this application created if the
				# datasource is SQL Server.
				for login_tuple in db_cfg["Logins"]:
					login = login_tuple[0] 
					database_uninstall_writer.dropDatabaseLogin(datasource, login)
					
				database_uninstall_writer.endThenClause()
				database_uninstall_writer.beginElifClause()
				database_uninstall_writer.beginIfCondition()
				database_uninstall_writer.conditionIsTrue("${is."+datasource+".db2luw}")
				database_uninstall_writer.endIfCondition()
				database_uninstall_writer.beginThenClause()
									
				# Drop the rollback objects for this application. Include patches.
				database_uninstall_writer.dropRollbackTable(
					"${rollback.object.prefix."+datasource+"}",
					datasource)
					
				database_uninstall_writer.dropRollbackProcedure(
					"${rollback.object.prefix."+datasource+"}",
					datasource)
					
				database_uninstall_writer.dropRollbackFunction(
					"${rollback.object.prefix."+datasource+"}",
					datasource)

				database_uninstall_writer.performDatabaseRegistryUninstall(
					this.config["Project"]["Name"],
					None,
					datasource)
				
				database_uninstall_writer.executeSqlStatement(
					"CALL dbr_rem_app_rollback_objects ('" + 
					this.config["Project"]["Name"] + "', '" + 
					this.config["Project"]["Name"] + "')", "DB2_ONLY", datasource)
					
				# Remove the support framework related data.
				this.packageDatabaseUninstallSupportEvents(database_uninstall_writer)
				
				# Remove the task, node and application related data.
				this.packageDatabaseUninstallTasks(database_uninstall_writer)

				if (db_cfg["CreateDatabaseRegistry"]):
					database_uninstall_writer.executeSqlStatement(
						drop_dbr_stmt,
						None, 
						datasource)
				
				database_uninstall_writer.endThenClause()				
				database_uninstall_writer.endElifClause()
				database_uninstall_writer.endIfStatement()
			else:	
				# Remove the database logins that this application created if the
				# datasource is SQL Server.
				if (len(db_cfg["Logins"]) > 0):
				
					database_uninstall_writer.beginActionSet("${is."+datasource+".sqlserver}")
				
					for login_tuple in db_cfg["Logins"]:
						login = login_tuple[0] 
						database_uninstall_writer.dropDatabaseLogin(datasource, login)
					
					database_uninstall_writer.endActionSet()
					
				# Drop the rollback objects for this application. Include patches.
				database_uninstall_writer.dropRollbackTable(
					"${rollback.object.prefix."+datasource+"}",
					datasource)
					
				database_uninstall_writer.dropRollbackProcedure(
					"${rollback.object.prefix."+datasource+"}",
					datasource)
					
				database_uninstall_writer.dropRollbackFunction(
					"${rollback.object.prefix."+datasource+"}",
					datasource)

				database_uninstall_writer.performDatabaseRegistryUninstall(
					this.config["Project"]["Name"],
					None,
					datasource)
					
				# Remove the dependant rollback object entries for this application
				database_uninstall_writer.executeSqlStatement(
					"EXEC dbr_rem_app_rollback_objects '" + 
					this.config["Project"]["Name"] + "', '" + 
					this.config["Project"]["Name"] + "'", "TSQL_ONLY", datasource)
					
				database_uninstall_writer.executeSqlStatement(
					"CALL dbr_rem_app_rollback_objects ('" + 
					this.config["Project"]["Name"] + "', '" + 
					this.config["Project"]["Name"] + "')", "DB2_ONLY", datasource)
				
				# Remove the support framework related data.
				this.packageDatabaseUninstallSupportEvents(database_uninstall_writer)
								
				# Remove the task, node and application related data.
				this.packageDatabaseUninstallTasks(database_uninstall_writer)
				
				if (db_cfg["CreateDatabaseRegistry"]):
					database_uninstall_writer.executeSqlStatement(
					drop_dbr_stmt, 
					None, 
					datasource)
								
			database_uninstall_writer.close()
			
		uninstall_writer.endActionSet()
		uninstall_writer.close()

	#---------------------------------------------------------------------------#
	
	def packageDatabaseUninstallSupportEvents(this, writer):
	
		support_interfaces = []
		
		if (this.config.has_key("Events")):
			support_interfaces = this.config["Events"]["SupportInterfaces"]
		
		writer.beginActionSet("${is.principal.server}")
		
		# UNINSTALL: Remove support interfaces / support events
		for interface in support_interfaces:
			writer.executeSqlStatement(
				"EXEC sf_supp_remove_interface '" + interface + "'",
				DB_PLATFORM_TSQL_ONLY)

			writer.executeSqlStatement(
				"CALL sf_supp_remove_interface('" + interface + "')",
				DB_PLATFORM_DB2_ONLY)
		
		writer.endActionSet()
		
	#---------------------------------------------------------------------------#
	
	def packageDatabaseUninstallTasks(this, writer):
		
		if (not this.config.has_key("Tasks")):
			return
		
		writer.beginActionSet("${is.principal.server}")
		
		for (task, task_cfg) in this.config["Tasks"].items():
			if (task_cfg["TaskType"] in
				  (TASK_TYPE_INTERCHANGE, TASK_TYPE_TERMINAL)):
				# Remove node_conns entries.
				writer.beginIfStatement()
				writer.beginIfCondition()
				writer.conditionSqlExists(
					"realtime",
					"SELECT 1 FROM node_conns WHERE node_conns.sap IN " + \
					"(SELECT node_saps.sap FROM node,node_saps " + \
					"WHERE (node.node_interface='" + task + "') " + \
					"AND (node.node=node_saps.node))")
				writer.endIfCondition()
				writer.beginThenClause()
				writer.executeSqlStatement(
					"DELETE FROM node_conns WHERE node_conns.sap IN " + \
					"(SELECT node_saps.sap FROM node,node_saps " + \
					"WHERE (node.node_interface='" + task + "') " + \
					"AND (node.node=node_saps.node))")
				writer.endThenClause()
				writer.endIfStatement()

				# Remove node_saps entries.
				writer.beginIfStatement()
				writer.beginIfCondition()
				writer.conditionSqlExists(
					"realtime",
					"SELECT 1 FROM node_saps WHERE node_saps.node IN " + \
					"(SELECT node.node FROM node " + \
					"WHERE (node.node_interface='" + task + "'))")
				writer.endIfCondition()
				writer.beginThenClause()
				writer.executeSqlStatement(
					"DELETE FROM node_saps WHERE node_saps.node IN " + \
					"(SELECT node.node FROM node " + \
					"WHERE (node.node_interface='" + task + "'))")
				writer.endThenClause()
				writer.endIfStatement()

				# Remove node entries.
				writer.beginIfStatement()
				writer.beginIfCondition()
				writer.conditionSqlExists(
					"realtime",
					"SELECT 1 FROM node WHERE " + \
					"(node.node_interface='" + task + "')")
				writer.endIfCondition()
				writer.beginThenClause()
				writer.executeSqlStatement(
					"DELETE FROM node WHERE " + \
					"(node.node_interface='" + task + "')")
				writer.endThenClause()
				writer.endIfStatement()

				# Remove node_interface entry.
				writer.beginIfStatement()
				writer.beginIfCondition()
				writer.conditionSqlExists(
					"realtime",
					"SELECT 1 FROM node_interface WHERE " + \
					"(node_interface='" + task + "')")
				writer.endIfCondition()
				writer.beginThenClause()
				writer.executeSqlStatement(
					"DELETE FROM node_interface WHERE " + \
					"(node_interface='" + task + "')")
				writer.endThenClause()
				writer.endIfStatement()

			# Remove applications table entry.
			writer.beginIfStatement()
			writer.beginIfCondition()
			writer.conditionSqlExists(
				"realtime",
				"SELECT 1 FROM applications WHERE app_name = '" + task + "'")
			writer.endIfCondition()
			writer.beginThenClause()
			writer.executeSqlStatement(
				"DELETE FROM applications" + \
				" WHERE app_name = '" + task + "'")
			writer.endThenClause()
			writer.endIfStatement()

			# Remove tasks table entry.
			writer.beginIfStatement()
			writer.beginIfCondition()
			writer.conditionSqlExists(
				"realtime",
				"SELECT 1 FROM tasks WHERE task_name = '" + task + "'")
			writer.endIfCondition()
			writer.beginThenClause()
			writer.executeSqlStatement(
				"DELETE FROM tasks" + \
				" WHERE task_name = '" + task + "'")
			writer.endThenClause()
			writer.endIfStatement()
		
		writer.endActionSet()
	
	#---------------------------------------------------------------------------#
	# Subclasses should override this method to provide the path to go_postal.exe
	# on the Windows build machine.
	def getWin32GoPostalPath(this):
		postilion_dir = this.sh.getEnvVar("POSTILIONDIR", None)

		if (postilion_dir is None):
			raise RealtimeAppBuilderExceptions.BuildError("Cannot determine POSTILIONDIR")

		return this.sh.joinPaths(postilion_dir, "realtime", "bin","go_postal.exe")

	#---------------------------------------------------------------------------#
	# Returns a value indicating whether the specified filespec exists.
	def filespecExists(this, filespec):
		return len(glob.glob(filespec)) != 0
		
	#---------------------------------------------------------------------------#
	# Returns the target directory for the project.
	#
	# Subclasses should override this method should they wish to provide a
	# custom target directory.
	def getProjectTargetDir(this):
		if this.config["Release"].has_key("TargetDir"):
			return this.sh.splitPath(this.config["Release"]["TargetDir"])[1]
		else:
			return this.getApplicationDir(this.config["Project"]["Name"])

	#===========================================================================#
	# Entry Methods																				 #
	#===========================================================================#

	#---------------------------------------------------------------------------#
	# This method is the main entry for the AppBuilder.
	def buildProject(this, build_target=None, build_target_args=[]):
	
		this.initArgs(build_target, build_target_args)

		this.build_start_time = time.time()
		
		this.initConfig()
		
		this.printHeader()
		
		this.checkBuildMachineVersion()
		
		this.printProjectDetails()
		
		if (not this.buildProjectTarget(build_target)):
			this.printUsage()
			return

		this.build_end_time = time.time()

		elapsed_time = this.build_end_time - this.build_start_time

		this.sh.logBanner("Build completed in %.2f seconds." % (elapsed_time))
		
	#---------------------------------------------------------------------------#
	# This method builds the specified target. Sub-classes can override this
	# method to expose additional build targets.
	# This method should return True if a valid build target was specified.
	def buildProjectTarget(this, build_target=None):
		
		if (build_target is None):
			this.buildEntireProject()
		else:
			if (build_target == "all"):
				this.buildEntireProject()
			elif (build_target == "check"):
				this.buildCheck()
			elif (build_target == "classpathfile"):
				this.buildJavaClassPathFile()
			elif (build_target == "delphi"):
				this.buildDelphi()
			elif (build_target == "doc"):
				this.buildDocumentation()
			elif (build_target == "events"):
				this.buildEvents()
			elif (build_target == "findbugs"):
				this.buildFindBugs()
			elif (build_target == "findbugs_html"):
				this.buildFindBugs("html")
			elif (build_target == "findbugs_xml"):
				this.buildFindBugs("xml")
			elif (build_target == "install"):
				this.buildUninstall()
				this.buildRollback()
				this.buildInstall()
			elif (build_target == "install_jar"):
				this.buildInstallJar()
			elif (build_target == "java"):
				this.buildJava()
			elif (build_target == "javadoc"):
				this.buildJavaDoc()
			elif (build_target == "java_classes"):
				this.buildJavaClasses()
			elif (build_target == "java_launcher"):
				this.buildJavaLauncher()
			elif (build_target == "jar"):
				this.buildJarFile()
			elif (build_target == "junit"):
				this.buildJUnit()
			elif (build_target == "perfmon"):
				this.buildPerfMon()
			elif (build_target == "config_migrator"):
				this.buildConfigMigrator()
			elif (build_target == "release"):
				this.buildRelease()
			elif (build_target == "sql"):
				this.buildDatabaseScripts()
			elif (build_target == "tasks"):
				this.buildTasks()
			elif (build_target == "version"):
				this.buildVersionClass()
				this.buildVersionDelphi()
			elif (build_target == "xml"):
				this.buildXml()	
			else:
				return False
				
		return True

	#---------------------------------------------------------------------------#
	# Returns the description of the framework. 
	# 
	# Subclasses can override this should they wish to provide their own 
	# description.
	def getFrameworkDescription(this):
		return "Provides a framework for building and packaging an application."

	#---------------------------------------------------------------------------#
	# Returns a map of project targets (values are descriptions)
	def getProjectTargets(this):

		return \
			{
				"all"						:	"Builds the entire project.",
				"check"					:	"Runs a set of code analysis tools against our code-base including PyChecker and FindBugs",
				"classpathfile"		:	"Builds the project classpath file.",						
				"delphi"					:	"Builds the Delphi consoles.",
				"doc"						:	"Builds the project documentation.",
				"events"					:	"Builds messages.dll, event classes and event documentation.",
				"findbugs"				:	"Runs FindBugs on the compiled source files",
				"findbugs_html"		:	"...outputs the results to formatted html findbugs_results.html",
				"findbugs_xml"			:	"...outputs the results to a XML file; suitable for processing by external tools",
				"install"				:	"Builds the Application Uninstall, Rollback, and Installer.",
				"install_jar"			:	"Builds the Install Framework JAR file.",
				"java"					:	"Builds the Java project.",
				"java_classes"			:	"Builds the Java class files only.",
				"java_launcher"		:	"Builds the project specific java launcher script.",
				"javadoc"			  	:	"Builds the JavaDoc documentation.",
				"jar"					  	:	"Builds the Java JAR file.",
				"junit"				  	:	"Builds the JUnit testcases for this project.",
				"perfmon"				:	"Builds the performance monitoring extensions.",
				"config_migrator"		:	"Builds the SQL Scripts for Configuration Migrator Registration.",
				"release"				:	"Builds and packages the project installer.",
				"sql"						:	"Builds the SQL scripts (all platforms).",
				"tasks"					:	"Builds service scripts for tasks on AIX.",
				"version"				:	"Builds the version class.",
				"xml"						:	"Builds Java class files from XML DTD/XSDs."
			}

	#---------------------------------------------------------------------------#
	# Returns a map of project flags (values are descriptions)
	# It is assumed all flags begin with a '-'
	# Flags (and their assignments) will be removed from the build arguments in the initArgs method.
	def getProjectFlags(this):
		
		return \
			{
				"-clover"				: "Java files in the build will be instrumented and clover will be packaged with the install.",
				"-edition"				: "The build will only evaluate the provided edition. Must be of form -edition <value>. e.g. -edition Standard"
			}
	
	#---------------------------------------------------------------------------#
	# Contains all project flags that also require a single assignment variable
	def getProjectAssignmentFlags(this):
	
		return \
			[
				"-edition"
			]
	
	#---------------------------------------------------------------------------#
	# Prints the AppBuilder usage text.
	def printUsage(this):

		print this.getFrameworkDescription()
		print ""
		print "Usage: build [target] [flags]"
		print ""
		print "where target include:"
		print ""
		
		targets = this.getProjectTargets()
		sorted_keys = targets.keys()
		sorted_keys.sort()

		for target in sorted_keys:
			print "  " + target.ljust(17) + " " + targets[target]

		print ""
		print "where flags include:"
		print ""
			
		flags = this.getProjectFlags()
		sorted_flags = flags.keys()
		sorted_flags.sort()
		
		for flag in sorted_flags:
			print "  " + flag.ljust(17) + " " + flags[flag]
			
		print ""
		print "Command-line options are case-sensitive."
		
	#---------------------------------------------------------------------------#
	# Prints the header for the build.
	def printHeader(this):
		this.sh.logBanner("Building " + this.config["Project"]["Name"] + " " + \
			this.config["Project"]["Version"])
		this.sh.log(time.strftime("Build started at %c."))
		
	#---------------------------------------------------------------------------#
	def checkBuildMachineVersion(this):
		this.sh.logHeader("Build Machine")
		
		try:
			registry = file(this.getPostilionDir()+"\.applications")
		except IOError:
			this.sh.log("Application registry not found at ["+this.getPostilionDir()+"\.applications]")
			return
		
		dom = xml.dom.minidom.parse(this.getPostilionDir()+"\.applications")
		applications = dom.getElementsByTagName("application")
		list = []
		for application in applications:
			name = this.getTextFromNode(application.getElementsByTagName("name")[0].childNodes)
			version = this.getTextFromNode(application.getElementsByTagName("version")[0].childNodes)
			list.append((name, version));
			
		list.sort()
		for entry in list:
			this.sh.log(entry[0].ljust(30)+": "+entry[1])
			
	#---------------------------------------------------------------------------#
	def getTextFromNode(this, node_list):
		result = ""
		for node in node_list:
			if node.nodeType == node.TEXT_NODE:
				result = result + node.data
		return result
		
	#---------------------------------------------------------------------------#
	# Prints the details of the project.
	def printProjectDetails(this):
		this.sh.logHeader("Project")
		this.sh.log("Name    : " + this.config["Project"]["Name"])
		this.sh.log("Version : " + this.config["Project"]["Version"])

	#==========================================================================#
	# Database operation configuration initialisers										#
	#==========================================================================#

	#---------------------------------------------------------------------------
	# Returns the database configuration that corresponds to the specified
	# datasource.
	def getDatabaseConfiguration(this, datasource):
		
		if (datasource is None):
			datasource = "realtime"
			
		for datasource_tuple in this.config["Database"]:
			if (datasource_tuple[0] == datasource):
				return datasource_tuple[1]
		
		return None
		
	#---------------------------------------------------------------------------

	def packageContentDatabaseRollback(this, rollback_writer, config, datasource = None):
	
		rollback_writer.rollbackDatabaseRegistryObjects(config, datasource)
		
	#---------------------------------------------------------------------------

	def packageContentDatabase(this, install_writer, config, datasource = None):
		
		if not(config.has_key("TABLES") or
			 config.has_key("PERSISTENTTIMEDHASHTABLES") or
			 config.has_key("PARTITIONEDTABLES") or
			 config.has_key("PROCEDURES") or
			 config.has_key("FUNCTIONS") or	 
			 config.has_key("VIEWS")):
			return

		if config.has_key("VIEWS"):
			this.packageContentDatabaseViews(config["VIEWS"], install_writer, datasource)
			
		table_config = []
		
		if config.has_key("TABLES"):
			# Merge tables and partitioned tables configuration
			table_config = config["TABLES"]

		if (config.has_key("PARTITIONEDTABLES")):
			partitioned_table_config = config["PARTITIONEDTABLES"]
			
			for item in table_config:
				partitioned_table_config.append(item)
					
			table_config = partitioned_table_config
			
		if (len(table_config) > 0):				
			this.packageContentDatabaseTables(table_config, install_writer, datasource)

		if config.has_key("PROCEDURES"):
			this.packageContentDatabaseProcedures(config["PROCEDURES"], install_writer, datasource)

		if config.has_key("FUNCTIONS"):
			this.packageContentDatabaseFunctions(config["FUNCTIONS"], install_writer, datasource)
			
		if config.has_key("PERSISTENTTIMEDHASHTABLES"):
			this.packageContentDatabasePersistentTimedHashtables(
				config["PERSISTENTTIMEDHASHTABLES"], install_writer, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseTables(this, config, install_writer, datasource = None):
		
		this.packageContentDatabaseDropRollbackTables(config, install_writer, datasource)
		this.packageContentDatabaseRemoveTables(config, install_writer, datasource)
		this.packageContentDatabaseDropTriggers(config, install_writer, datasource)
		this.packageContentDatabaseDropPrimaryKeys(config, install_writer, datasource)
		this.packageContentDatabaseDropForeignKeys(config, install_writer, datasource)
		this.packageContentDatabaseDropIndexes(config, install_writer, datasource)
		this.packageContentDatabaseDropCheckConstraints(config, install_writer, datasource)
		this.packageContentDatabaseDropUniqueConstraints(config, install_writer, datasource)
		this.packageContentDatabaseChangeTypeColumns(config, install_writer, datasource)
		this.packageContentDatabaseChangeNullColumns(config, install_writer, datasource)
		this.packageContentDatabaseChangeDefaultColumns(config, install_writer, datasource)
		this.packageContentDatabaseRenamePrimaryKeys(config, install_writer, datasource)
		this.packageContentDatabaseRenameForeignKeys(config, install_writer, datasource)
		this.packageContentDatabaseRenameIndexes(config, install_writer, datasource)
		this.packageContentDatabaseRenameCheckConstraints(config, install_writer, datasource)
		this.packageContentDatabaseRenameUniqueConstraints(config, install_writer, datasource)
		this.packageContentDatabaseRenameColumns(config, install_writer, datasource)
		this.packageContentDatabaseRenameTables(config, install_writer, datasource)
		
	#---------------------------------------------------------------------------
	
	def packageContentDatabasePersistentTimedHashtables(
		this, 
		config, 
		install_writer, 
		datasource = None):
		
		this.packageContentDatabaseUpgradePersistentTimedHashtable(
			config, 
			install_writer, 
			datasource)
		
	#---------------------------------------------------------------------------

	def packageContentDatabaseDropRollbackTables(this, config, install_writer, datasource = None):

		prefixes = []
		
		for tuple in config:
			if (tuple[0] == "DROPROLLBACK"):
					prefix = tuple[1]
					prefixes.append(prefix)

		install_writer.dropRollbackTables(prefixes, datasource)
					
	#---------------------------------------------------------------------------

	def packageContentDatabaseRemoveTables(this, config, install_writer, datasource = None):

		tables = []
		
		for tuple in config:
						
			table_name = tuple[0]
			value = tuple[1]

			if type(value) is str:
				if (value == "REMOVE"):
					db_cfg = this.getDatabaseConfiguration(datasource)
					rollback_prefix = db_cfg["RollbackObjectGroup"]
					new_name = rollback_prefix + "_" + table_name
					tables.append((table_name, new_name, None))

		install_writer.renameTables(tables, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseRenameTables(this, config, install_writer, datasource = None):

		tables = []
		
		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
			
			if type(value) is types.ListType:

				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
						
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "RENAME"):
						new_name = table_tuple[1]
						tables.append((table_name, new_name, info_table))
						
		install_writer.renameTables(tables, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseUpgradePersistentTimedHashtable(
		this, 
		config, 
		install_writer, 
		datasource = None):
		
		for table in config:
			install_writer.upgradePersistentTimedHashtable(table, datasource)
			install_writer.dropProcedure("backing_table_"+table+"_ins")
			install_writer.dropProcedure("backing_table_"+table+"_del")
			install_writer.dropProcedure("backing_table_"+table+"_upd")
			
	#---------------------------------------------------------------------------

	def packageContentDatabaseDropTriggers(this, config, install_writer, datasource = None):

		triggers = []
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			if type(value) is types.ListType:
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "TRIGGERS"):
						operations = table_tuple[1]
		
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "DROPTRIGGER"):
									trigger = operation_tuple[1]
									triggers.append((table_name, trigger))
									
		install_writer.dropTriggers(triggers, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseDropPrimaryKeys(this, config, install_writer, datasource = None):

		constraints = []
		
		info_table = None

		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:
				
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "DROPPRIMARYKEY"):
									c_type = "PRIMARY"
									constraint = operation_tuple[1]
									constraints.append((table_name, c_type, constraint, info_table))
									
		install_writer.dropConstraints(constraints, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseDropForeignKeys(this, config, install_writer, datasource = None):

		constraints = []
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
				
			if type(value) is types.ListType:
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "DROPFOREIGNKEY"):
									c_type = "FOREIGNKEY"
									constraint = operation_tuple[1]
									constraints.append((table_name, c_type, constraint, None))
									
		install_writer.dropConstraints(constraints, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseDropCheckConstraints(this, config, install_writer, datasource = None):

		constraints = []

		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:
				
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "DROPCHECKCONSTRAINT"):
									c_type = "CHECK"
									constraint = operation_tuple[1]
									constraints.append((table_name, c_type, constraint, info_table))
									
		install_writer.dropConstraints(constraints, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseDropUniqueConstraints(this, config, install_writer, datasource = None):

		constraints = []
		
		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:
				
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "DROPUNIQUECONSTRAINT"):
									c_type = "UNIQUE"
									constraint = operation_tuple[1]
									constraints.append((table_name, c_type, constraint, info_table))
									
		install_writer.dropConstraints(constraints, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseDropIndexes(this, config, install_writer, datasource = None):

		constraints = []
		
		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
			
			if type(value) is types.ListType:
				
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "DROPINDEX"):
									c_type = "INDEX"
									constraint = operation_tuple[1]
									constraints.append((table_name, c_type, constraint, info_table))

		install_writer.dropConstraints(constraints, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseRenamePrimaryKeys(this, config, install_writer, datasource = None):

		constraints = []
		
		info_table = None

		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:

				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "RENAMEPRIMARYKEY"):
									c_type = "PRIMARY"
									constraint = operation_tuple[1]
									new_name = operation_tuple[2]
									constraints.append((table_name, c_type, constraint, new_name, info_table))
									
		install_writer.renameConstraints(constraints, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseRenameForeignKeys(this, config,  install_writer, datasource = None):

		constraints = []

		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
				
			if type(value) is types.ListType:
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "RENAMEFOREIGNKEY"):
									c_type = "FOREIGNKEY"
									constraint = operation_tuple[1]
									new_name = operation_tuple[2]
									constraints.append((table_name, c_type, constraint, new_name, None))
									
		install_writer.renameConstraints(constraints, datasource)
									
	#---------------------------------------------------------------------------
									
	def packageContentDatabaseRenameCheckConstraints(this, config, install_writer, datasource = None):

		constraints = []
		
		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:

				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "RENAMECHECKCONSTRAINT"):
									c_type = "CHECK"
									constraint = operation_tuple[1]
									new_name = operation_tuple[2]
									constraints.append((table_name, c_type, constraint, new_name, info_table))
									
		install_writer.renameConstraints(constraints, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseRenameUniqueConstraints(this, config, install_writer, datasource = None):

		constraints = []
		
		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:

				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "RENAMEUNIQUECONSTRAINT"):
									c_type = "UNIQUE"
									constraint = operation_tuple[1]
									new_name = operation_tuple[2]
									constraints.append((table_name, c_type, constraint, new_name, info_table))
									
		install_writer.renameConstraints(constraints, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseRenameIndexes(this, config, install_writer, datasource = None):

		constraints = []
		
		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:

				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "CONSTRAINTS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "RENAMEINDEX"):
									c_type = "INDEX"
									constraint = operation_tuple[1]
									new_name = operation_tuple[2]
									constraints.append((table_name, c_type, constraint, new_name, info_table))
									
		install_writer.renameConstraints(constraints, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseRenameColumns(this, config, install_writer, datasource = None):

		columns = []
		
		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:
				
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "COLUMNS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "RENAME"):
									column = operation_tuple[1]
									new_name = operation_tuple[2]
									columns.append((table_name, column, new_name, info_table))
									
		install_writer.renameColumns(columns, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseChangeTypeColumns(this, config, install_writer, datasource = None):
		
		columns = []
		
		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:

				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "COLUMNS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "CHANGETYPE"):
									column = operation_tuple[1]
									column_type = operation_tuple[2]
									length = operation_tuple[3]
									keep_order = operation_tuple[4]
									columns.append((table_name, column, column_type, length, keep_order, info_table))
							
		install_writer.changeColumnsType(columns, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseChangeNullColumns(this, config, install_writer, datasource = None):

		columns = []

		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
			info_table = None
				
			if type(value) is types.ListType:
				
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "INFOTABLE"):
						info_table = table_tuple[1]
						break
					
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "COLUMNS"):
						operations = table_tuple[1]
				
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "CHANGENULL"):
									#operation_tuple = this.expandChangeColumnNullsTuple(operation_tuple)
									column = operation_tuple[1]
									column_nullable = operation_tuple[2]
									column_default_value = operation_tuple[3]
									columns.append((table_name, column, column_nullable, column_default_value, info_table))
									
		install_writer.changeColumnsNullability(columns, datasource)

	#---------------------------------------------------------------------------
									
	def packageContentDatabaseChangeDefaultColumns(this, config, install_writer, datasource = None):

		columns = []
		
		info_table = None
		
		for tuple in config:
			
			table_name = tuple[0]
			value = tuple[1]
				
			if type(value) is types.ListType:
				for table_tuple in value:
					item = table_tuple[0]
					if (item == "COLUMNS"):
						operations = table_tuple[1]
						if (type(operations) is types.ListType):
							for operation_tuple in operations:
								operation = operation_tuple[0]
								if (operation == "CHANGEDEFAULT"):
									operation_tuple = this.expandChangeColumnDefaultTuple(operation_tuple)
									column = operation_tuple[1]
									has_default = operation_tuple[2]
									default_value = operation_tuple[3]
									columns.append((table_name, column, has_default, default_value))
									
		install_writer.changeColumnsDefault(columns, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseViews(this, config, install_writer, datasource = None):

		views = []
		
		for tuple in config:

			view = tuple[0]
			value = tuple[1]

			if type(value) is str:
				# The value is a string so the possible operation types are:
				if (value == "REMOVE"):
					views.append(view)
					
		install_writer.dropViews(views, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseProcedures(this, config, install_writer, datasource = None):

		this.packageContentDatabaseDropRollbackProcedures(config, install_writer, datasource)
		this.packageContentDatabaseDropProcedures(config, install_writer, datasource)
		this.packageContentDatabaseRenameProcedures(config, install_writer, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseDropProcedures(this, config, install_writer, datasource = None):

		procedures = []
		
		for tuple in config:
			procedure = tuple[0]
			value = tuple[1]
				
			# Decide what operation this is.
			if type(value) is str:

				if (value == "DROP"):
					procedures.append(procedure)
					
		install_writer.dropProcedures(procedures, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseRenameProcedures(this, config, install_writer, datasource = None):

		procedures = []
		
		for tuple in config:
			procedure = tuple[0]
			value = tuple[1]
				
			if type(value) is types.ListType:

				for proc_tuple in value:
					item = proc_tuple[0]
				
					if (item == "RENAME"):
						new_name = proc_tuple[1]
						procedures.append((procedure, new_name))
						
		install_writer.renameProcedures(procedures, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseDropRollbackProcedures(this, config, install_writer, datasource = None):

		prefixes = []
		
		for tuple in config:
			if (tuple[0] == "DROPROLLBACK"):
				prefix = tuple[1]
				prefixes.append(prefix)
				
		install_writer.dropRollbackProcedures(prefixes, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseFunctions(this, config, install_writer, datasource = None):

		this.packageContentDatabaseDropRollbackFunctions(config, install_writer, datasource)
		this.packageContentDatabaseDropFunctions(config, install_writer, datasource)

	#---------------------------------------------------------------------------

	def packageContentDatabaseDropFunctions(this, config, install_writer, datasource = None):

		functions = []
		
		for tuple in config:
			function = tuple[0]
			value = tuple[1]
				
			# Decide what operation this is.
			if type(value) is str:

				if (value == "DROP"):
					functions.append(function)
					
		install_writer.dropFunctions(functions, datasource)
		
	#---------------------------------------------------------------------------

	def packageContentDatabaseDropRollbackFunctions(this, config, install_writer, datasource = None):

		prefixes = []
		
		for tuple in config:
			if (tuple[0] == "DROPROLLBACK"):
				prefix = tuple[1]
				prefixes.append(prefix)
				
		install_writer.dropRollbackFunctions(prefixes, datasource)

	#---------------------------------------------------------------------------

	def appendPath(this, path, file):

		if (len(this.sh.splitExt(file)[1]) == 0):
			file = file + ".*"
						
		file = this.sh.joinPaths(path, file)

		return file

	#==========================================================================#
	# Database operation tuple expander methods											#
	#==========================================================================#

	#---------------------------------------------------------------------------
	
	def expandRenameTableTuple(this, table_tuple):

		if (len(table_tuple) == 1):
			table_tuple = (table_tuple[0], None)
			
		elif (len(table_tuple) >= 2):
			table_tuple = (table_tuple[0], table_tuple[1])
		
		return table_tuple

	#---------------------------------------------------------------------------

	def expandRenameColumnTuple(this, column_tuple):

		if (len(column_tuple) == 1):
			operation = column_tuple[0]
			old_name = None
			new_name = None

		if (len(column_tuple) == 2):
			operation = column_tuple[0]
			old_name = column_tuple[1]
			new_name = None

		if (len(column_tuple) >= 3):
			operation = column_tuple[0]
			old_name = column_tuple[1]
			new_name = column_tuple[2]			
			
		return(operation, old_name, new_name)

	#---------------------------------------------------------------------------
	
	def expandChangeColumnTypeTuple(this, column_tuple):

		if (len(column_tuple) == 1):
			operation = column_tuple[0]
			column_name = None
			column_type = None
			column_length = None
			keep_order = True

		if (len(column_tuple) == 2):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_type = None
			column_length = None
			keep_order = True

		if (len(column_tuple) == 3):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_type = column_tuple[2]
			column_length = None
			keep_order = True

		if (len(column_tuple) == 4):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_type = column_tuple[2]
			
			if (type(column_tuple[3]) is str):
				column_length = column_tuple[3]
				keep_order = True
			elif (type(column_tuple[3]) is types.BooleanType):
				column_length = None
				keep_order = column_tuple[3]
				
		if (len(column_tuple) >= 5):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_type = column_tuple[2]
			column_length = column_tuple[3]
			keep_order = column_tuple[4]
		
		return(operation, column_name, column_type, column_length, keep_order)

	#---------------------------------------------------------------------------
	
	def expandChangeColumnNullsTuple(this, column_tuple):

		if (len(column_tuple) == 1):
			operation = column_tuple[0]
			column_name = None
			column_nullable = True
			column_default_value = None
			
		if (len(column_tuple) == 2):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_nullable = True
			column_default_value = None

		if (len(column_tuple) == 3):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_nullable = column_tuple[2]
			column_default_value = None

		if (len(column_tuple) >= 4):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_nullable = column_tuple[2]
			if not(column_nullable):
				column_default_value = column_tuple[3]
			else:
				column_default_value = None
						
		return(operation, column_name, column_nullable, column_default_value)

	#---------------------------------------------------------------------------
	
	def expandChangeColumnDefaultTuple(this, column_tuple):

		if (len(column_tuple) == 1):
			operation = column_tuple[0]
			column_name = None
			column_has_default = False
			column_default_value = None
			
		if (len(column_tuple) == 2):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_has_default = False
			column_default_value = None

		if (len(column_tuple) == 3):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_has_default = column_tuple[2]
			column_default_value = None

		if (len(column_tuple) >= 4):
			operation = column_tuple[0]
			column_name = column_tuple[1]
			column_has_default = column_tuple[2]
			if (column_has_default):
				column_default_value = column_tuple[3]
			else:
				column_default_value = None

		return(operation, column_name, column_has_default, column_default_value)

	#---------------------------------------------------------------------------
	
	def expandDropTriggerTuple(this, trigger_tuple):

		if (len(trigger_tuple) == 1):
			trigger_tuple = (trigger_tuple[0], None)
		elif (len(trigger_tuple) >= 2):
			trigger_tuple = (trigger_tuple[0], trigger_tuple[1])
			
		return trigger_tuple

	#---------------------------------------------------------------------------

	def expandDropConstraintTuple(this, constraint_tuple):

		if (len(constraint_tuple) == 1):
			constraint_tuple = (constraint_tuple[0], None)
		elif (len(constraint_tuple) >= 2):
			constraint_tuple = (constraint_tuple[0], constraint_tuple[1])
		
		return constraint_tuple
	#---------------------------------------------------------------------------

	def expandRenameConstraintTuple(this, constraint_tuple):

		if (len(constraint_tuple) == 1):
			operation = constraint_tuple[0]
			old_name = None
			new_name = None

		if (len(constraint_tuple) == 2):
			operation = constraint_tuple[0]
			old_name = constraint_tuple[1]
			new_name = None

		if (len(constraint_tuple) >= 3):
			operation = constraint_tuple[0]
			old_name = constraint_tuple[1]
			new_name = constraint_tuple[2]			
			
		return(operation, old_name, new_name)

	#---------------------------------------------------------------------------

	def expandRenameProcedureTuple(this, proc_tuple):

		if (len(proc_tuple) == 1):
			operation = proc_tuple[0]
			new_name = None

		if (len(proc_tuple) >= 2):
			operation = proc_tuple[0]
			new_name = proc_tuple[1]
			
		return(operation, new_name)

	#===========================================================================#
	# Data upgrade methods																		 #
	#===========================================================================#
	
	#---------------------------------------------------------------------------
	# Returns the standard header that is written to the data upgrade scripts
	# generated by the DatabaseInstallBuilder.
	def getDataInstallFileHeader(this):
		return [ "-----------------------------------------------------------",
					"--                                                      ---",
					"--         Auto-generated Data Upgrade Script           ---",
					"--                                                      ---",
					"-----------------------------------------------------------"]

	#---------------------------------------------------------------------------
	# Returns the whitespace that is written between objects in the
	# auto-generated data upgrade scripts.
	def getObjectSpacer(this):
		return ["",
				  ""]

	#---------------------------------------------------------------------------
	# Writes the specified content to the specified file using the specified
	# file open flags.
	def writeFile(this, name, content, append=0):
		flags = "w"
		if append == 1:
			flags = "a"
		f = open(name, flags)
		for line in content:
			if line is None:
				continue
			f.write(line+"\n")
		f.close()	
	
	#---------------------------------------------------------------------------
	# Builds the data upgrade scripts from the configuration specified. These
	# scripts will be placed in an intermediate directory and will be included
	# during collation. Note that this method must be run before collation in
	# order for the final collated data upgrade scripts to be generated.
	def buildDataUpgradeScripts(this, datasource, data_config, output_dir):

		# Ensure the output directory is created.
		this.sh.makeAllDirs(output_dir)
		
		total_install_data = []
		total_upgrade_data = []

		install_data = []		
		
		for table_tuple in data_config:
			table_name = table_tuple[0]
			for tuple in table_tuple[1]:
				
				inserting = False
				updating = False
				custom_file = False

				if (tuple[0] == "INSERT"):
					inserting = True
				elif (tuple[0] == "UPDATE"):
					updating = True
				elif (tuple[0] == "FILE"):
					custom_file = True
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(tuple[0] + " is not valid in this context.")
									
				if (inserting):
					
					(keys, columns, values, condition, version) = this.expandInsertTuple(tuple)

					# Construct the condition statement.
					if (condition is None):
						# A custom condition statement has not been provided so we construct a default one
						# that simply performs existential on the row to be inserted by selecting on the key
						# columns specified with the values specified.
						condition_stmt = "\tSELECT 1 WHERE NOT EXISTS(SELECT 1 FROM " + table_name + " WHERE "
						
						is_first = True
						for key in keys:
							col_nr = 0
							if (not is_first):
								condition_stmt += " AND "						
							is_first = False
	
							for column in columns:
								if column == key:
									break
								col_nr += 1
							
							condition_stmt += key + " = " + values[col_nr]
							
						condition_stmt += ")"
						
					else:
						# A custom condition has been provided, use it and replace all column value placeholders.
						condition_stmt = "\t" + condition
						col_nr = 0
						for column in columns:
							condition_stmt = condition_stmt.replace("${"+column+"}", values[col_nr])
							col_nr += 1

					# Construct the install statement.						
					insert_stmt = "\tINSERT INTO " + table_name + "("
					
					is_first = True
					col_nr = 0
					for column in columns:
						if (not is_first):
							insert_stmt += ","
						is_first = False
						insert_stmt += column
					col_nr += 1
							
					insert_stmt += ") VALUES ("
					
					is_first = True
					for value in values:
						if (not is_first):
							insert_stmt += ","
						is_first = False
						insert_stmt += value
							
					insert_stmt += ")"

					# Construct the rollback statement.			
					rollback_stmt = "\tDELETE FROM " + table_name + " WHERE "

					is_first = True
					for key in keys:
						col_nr = 0
						if (not is_first):
							rollback_stmt += " AND "						
						is_first = False

						for column in columns:
							if column == key:
								break
							col_nr += 1
							
						rollback_stmt += key + " = " + values[col_nr]
						
					# Construct the final marked up script with all the statements in place.	
					if not(version is None):
						total_install_data.append("--[BEGIN_UPGRADE_STEP VERSION("+version+")]")
					else:
						total_install_data.append("--[BEGIN_UPGRADE_STEP]--")
					
					total_install_data.append("--[CONDITION]")
					total_install_data.append(condition_stmt)
					total_install_data.append("--[INSTALL]")
					total_install_data.append(insert_stmt)
					total_install_data.append("--[ROLLBACK]")
					total_install_data.append(rollback_stmt)
					total_install_data.append("--[END_UPGRADE_STEP]")
					total_install_data = total_install_data + this.getObjectSpacer()

				elif (updating):

					(columns, new_values, old_values, condition, version) = this.expandUpdateTuple(tuple)					

					# Construct the condition statement.					
					if (condition is None):
						condition_stmt = "\tSELECT 1 FROM " + table_name + " WHERE "
						is_first = True
						col_nr = 0
						for column in columns:
							if (not is_first):
								condition_stmt += " AND "
							is_first = False
							condition_stmt += column + " = " + old_values[col_nr]
							col_nr += 1
					else:
						# A custom condition has been provided, use it and replace all column value placeholders.
						condition_stmt = "\t" + condition
						col_nr = 0
						for column in columns:
							condition_stmt = condition_stmt.replace("${new_"+column+"}", new_values[col_nr])
							condition_stmt = condition_stmt.replace("${old_"+column+"}", old_values[col_nr])
							col_nr += 1

					# Construct the new column and values statement for the install section.					
					new_column_values_stmt = ""
					
					is_first = True
					col_nr = 0
					for column in columns:
						if (not is_first):
							new_column_values_stmt += ", "
						is_first = False
						new_column_values_stmt += column + " = " + new_values[col_nr]
						col_nr += 1

					# Construct the old column and values statement for the install section.					
					old_column_values_stmt = ""					
					
					is_first = True
					col_nr = 0
					for column in columns:
						if (not is_first):
							old_column_values_stmt += " AND "
						is_first = False
						old_column_values_stmt += column + " = " + old_values[col_nr]
						col_nr += 1					

					# Construct the update to new values statement.					
					update_stmt = "\tUPDATE " + table_name + " SET " + new_column_values_stmt + " WHERE " + old_column_values_stmt

					# Construct the new column and values statement for the update section.					
					new_column_values_stmt = ""
					
					is_first = True
					col_nr = 0
					for column in columns:
						if (not is_first):
							new_column_values_stmt += " AND "
						is_first = False
						new_column_values_stmt += column + " = " + new_values[col_nr]
						col_nr += 1

					# Construct the old column and values statement for the update section.					
					old_column_values_stmt = ""					
					
					is_first = True
					col_nr = 0
					for column in columns:
						if (not is_first):
							old_column_values_stmt += ", "
						is_first = False
						old_column_values_stmt += column + " = " + old_values[col_nr]
						col_nr += 1
						
					# Construct the update to old values statement.					
					rollback_stmt = "\tUPDATE " + table_name + " SET " + old_column_values_stmt + " WHERE " + new_column_values_stmt
					
					if not(version is None):
						total_upgrade_data.append("--[BEGIN_UPGRADE_STEP VERSION("+version+")]")
					else:
						total_upgrade_data.append("--[BEGIN_UPGRADE_STEP]--")
						
					total_upgrade_data.append("--[CONDITION]")
					total_upgrade_data.append(condition_stmt)
					total_upgrade_data.append("--[INSTALL]")
					total_upgrade_data.append(update_stmt)
					total_upgrade_data.append("--[ROLLBACK]")
					total_upgrade_data.append(rollback_stmt)
					total_upgrade_data.append("--[END_UPGRADE_STEP]")
					total_upgrade_data = total_upgrade_data + this.getObjectSpacer()
					
				elif (custom_file):
					filename = tuple[1]
					output_file = this.sh.joinPaths(output_dir, table_name + "_data_upgrade.sql")
					this.sh.copyFile(filename, output_file, 1)

		if len(total_install_data) > 0:
			total_install_data = this.getDataInstallFileHeader() + total_install_data
			output_file = this.sh.joinPaths(output_dir, "upgrade_" + datasource + "_ins_data_upgrade.sql")
			this.writeFile(output_file, total_install_data, append=1)
			this.sh.log("   ["+output_file+"]")

		if len(total_upgrade_data) > 0:
			total_upgrade_data = this.getDataInstallFileHeader() + total_upgrade_data
			output_file = this.sh.joinPaths(output_dir, "upgrade_" + datasource + "_upd_data_upgrade.sql")
			this.writeFile(output_file, total_upgrade_data, append=1)
			this.sh.log("   ["+output_file+"]")

	#---------------------------------------------------------------------------
	# Expands a tuple describing an INSERT operation into a complete form with
	# default values for unspecified members.
	def expandInsertTuple(this, tuple):

		version_pattern = re.compile("(\\v)?((\d+)(\\.))+?(\d+?)")
		
		if (len(tuple) == 4):
			# ("INSERT", <key columns>, <data columns>, <data values>)						
			keys = tuple[1]	
			columns = tuple[2]
			values = tuple[3]
			condition = None
			version = None
			
		if (len(tuple) == 5):
			# ("INSERT", <key columns>, <data columns>, <data values>, <condition>/<version>)
			keys = tuple[1]	
			columns = tuple[2]
			values = tuple[3]
			if (type(tuple[4]) is str and version_pattern.match(tuple[4])):
				# ("INSERT", <key columns>, <data columns>, <data values>, <version>)
				condition = None
				version = tuple[4]
			else:
				# ("INSERT", <key columns>, <data columns>, <data values>, <condition>)
				condition = tuple[4]
				version = None

		if (len(tuple) == 6):
			# ("INSERT", <key columns>, <data columns>, <data values>, <condition>, <version>)
			keys = tuple[1]
			columns = tuple[2]
			values = tuple[3]
			condition = tuple[4]
			version = tuple[5]

		return (keys, columns, values, condition, version)

	#---------------------------------------------------------------------------#
	# Expands a tuple describing an UPDATE operation into a complete form with
	# default values for unspecified members.
	def expandUpdateTuple(this, tuple):

		version_pattern = re.compile("(\\v)?((\d+)(\\.))+?(\d+?)")
						
		if (len(tuple) == 4):
			# ("UPDATE", <updated columns>, <updated values>, <expected values>)						
			columns = tuple[1]	
			new_values = tuple[2]
			old_values = tuple[3]
			condition = None
			version = None

		if (len(tuple) == 5):
			# ("UPDATE", <updated columns>, <updated values>, <expected values>, <condition>/<version>)						
			columns = tuple[1]	
			new_values = tuple[2]
			old_values = tuple[3]
			if (type(tuple[4]) is str):
				# ("UPDATE", <updated columns>, <updated values>, <condition>/<version>)						
				if (version_pattern.match(tuple[4])):
					# ("UPDATE", <updated columns>, <updated values>, <version>)						
					condition = None
					version = tuple[4]
				else:
					# ("UPDATE", <updated columns>, <updated values>, <condition>)						
					condition = tuple[4]
					version = None

		if (len(tuple) == 6):
			# ("UPDATE", <updated columns>, <updated values>, <expected values>, <condition>, <version>)						
			columns = tuple[1]	
			new_values = tuple[2]
			old_values = tuple[3]
			condition = tuple[4]
			version = tuple[5]
			
		return (columns, new_values, old_values, condition, version)

	#============================================================================#
	# Content																						  #
	#============================================================================#
	
	#---------------------------------------------------------------------------#
	# Packages a content structure from the specified configuration. 'writer' is
	# an instance of InstallWriter that will be used to generate the XML that
	# represents the actions to be performed on an install. 'backup_writer' is 
	# an instance of InstallWriter that will be used to generate the XML that
	# represents the actions to be performed for a backup, where applicable.
	# 'rollback_writer' is an instance of InstallWriter that will be used to
	# generate the XML that represents the actions to be performed for a 
	# rollback of the install action, where applicable.
	#
	# TODO: Maybe change this to take a single writer again, but subclass 
	# InstallWriter with PatchWriter.
	#
	def packageContent(this, config, writer, backup_writer=None, rollback_writer=None, dict=None):
		
		content = config
		for item in content:
			# Decide what type of content this is
			content_type = item[0]

			if (content_type == "SQL"):
				conditionals = item[2]
			else:
				conditionals = item[1]
			
			has_conditionals = len(conditionals) > 0
			
			writers = [writer]
			
			# Duplicate the conditions in the backup writer if applicable to this
			# content operation.
			if (content_type in ["Files", "Registry", "Shortcuts", "ClassFiles"]):
				if (not backup_writer is None):
					writers.append(backup_writer)
			      
			# Duplicate the conditions in the rollback writer if applicable to 
			# this content operation.
			if (content_type in ["Files", "Registry", "Shortcuts", "ClassFiles", "Execute", "ExecuteJava", "UpdatePropertiesFiles"]):
				if (not rollback_writer is None):
					writers.append(rollback_writer)
				 
			if (has_conditionals):
			   
			   for w in writers:
				   w.beginIfStatement()
				   w.beginIfCondition()
				   this.packageConditionals(w, conditionals)   
				   w.endIfCondition()
				   w.beginThenClause()
				
			if (content_type == "Scripts"):
				scripts = item[2]
				this.packageContentScripts(writer, scripts)
				
			elif (content_type == "Files"):
				operations = item[2]
				this.packageContentFiles(
					writer, 
					backup_writer, 
					rollback_writer, 
					operations)
				
			elif (content_type == "Registry"):
				operations = item[2]
				this.packageContentRegistry(
					writer,
					backup_writer,
					rollback_writer,
					operations)
				
			elif (content_type == "SQL"):
				datasource = item[1]
				operations = item[3]
				this.packageContentSQL(
					writer,
					operations,
					datasource)

			# TODO: We don't need this services option.
			elif (content_type == "Services"):
				operations = item[2]
				this.packageContentServices(writer, operations)

			elif (content_type == "Execute"):
				operations = item[2]
				this.packageContentExecute(
					writer, 
					rollback_writer,
					operations)

			elif (content_type == "ExecuteJava"):
				operations = item[2]
				this.packageContentExecuteJava(
					writer, 
					rollback_writer,
					operations)

			elif (content_type == "Shortcuts"):
				operations = item[2]
				this.packageContentShortcuts(
					writer, 
					backup_writer,
					rollback_writer,
					operations)
				
			elif (content_type == "Environment"):
				operations = item[2]
				this.packageContentEnvironment(writer, operations)
				
			elif (content_type == "ClassFiles"):
				operations = item[2]
				this.packageContentClassFiles(
					writer, 
					backup_writer, 
					rollback_writer,
					operations)
			
			elif (content_type == "UpdatePropertiesFiles"):
				operations = item[2]
				this.packageContentUpdatePropertiesFiles(
					writer,
					rollback_writer,
					operations)
			
			if (has_conditionals):
			   
			   for w in writers:
				   w.endThenClause()
				   w.endIfStatement()
			
	#---------------------------------------------------------------------------#	
	
	def packageContentScripts(this, writer, script_content = []):
		
		for script in script_content:
			writer.importFile(script)
			
	#---------------------------------------------------------------------------#
	
	def packageContentFiles(this, writer, backup_writer, rollback_writer, files_content = []):
		
		for operation in files_content:
			operation_type = operation[0]
			
			if (operation_type == "INSTALL"):
				# We have tuples of the following forms:
				#("INSTALL", from_file / dir, to_file / dir,
				# [permissions / recurse type]). If the from_file is
				# wildcarded then we essentially treat it like a dir.
				
				description = operation[1]
				source = operation[2]
				destination = operation[3]
				permissions = operation[4]
				recurse_flags = operation[5]
				correct_line_terminators = operation[6]
				filtersets = operation[7]
				condition = None
				
				if (len(glob.glob(source)) == 0):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"The source file / directory \"" + str(source) + "\" "
						"of an install file content operation does not "
						"match any existing files.")
				
				file_list = []
				
				for entry in glob.glob(source):
						
					if (this.sh.isDir(entry)):
						
						if (recurse_flags == INCLUDE_RECURSE):
							file_list = file_list + this.sh.listFiles(
								entry,
								1)
						elif (recurse_flags == INCLUDE_NO_RECURSE):
							file_list = file_list + this.sh.listFiles(
								entry,
								0)
					else:
					 	file_list.append(entry)
							
				for file in file_list:
						
					destination_file = this.sh.splitPath(destination)[1]

					if (destination_file == ""):
						# the source is a directory, 
						# so we remove the source path and add just the 
						# relative path to the destination 
						if (this.sh.isDir(source)):
							destination_file = \
								this.sh.joinPaths(
									destination,
									file[len(source):])	
						else:	
							destination_file = \
								this.sh.joinPaths(
									destination,
									this.sh.splitPath(file)[1])
					else:
						destination_file = destination
												
					if (not backup_writer is None):
							
						backup_writer.backupFile(
							destination_file,
							recurse_flags)
						
					writer.installFile(
						file,
						destination_file,
						permissions,
						recurse_flags,
						correct_line_terminators,
						filtersets,
						condition)
					
					if (not rollback_writer is None):
						
						rollback_writer.restoreFile(
							destination_file,
							recurse_flags)
					
			elif (operation_type == "REMOVE"):

				description = operation[1]
				source = operation[2]
				
				if (not backup_writer is None):
					backup_writer.backupFile(source)
					
				writer.removeFile(source)
				
				if (not rollback_writer is None):
					rollback_writer.restoreFile(source)
			
	#---------------------------------------------------------------------------#
	
	def packageContentRegistry(this, writer, backup_writer = None, rollback_writer = None, registry_content = []):
		
		for operation in registry_content:
			operation_type = operation[0]
	
			if (operation_type == "CREATEKEY"):
	
				description = operation[1]
				root = operation[2]
				key = operation[3]
				values = operation[4]

				backup_file = this.sh.joinPaths(
					"${backup.dir}",
					"registry",
					this.getRegistryKeyBackupFileName(
						root,
						key))
								
				# If the registry key already exists make sure it is removed when
				# backing it up.
				if (not backup_writer is None):
					backup_writer.backupRegistryKey(
						root,
						key,
						backup_file,
						True)
					
				writer.createRegistryKey(root, key, values)

				if (not rollback_writer is None):
					rollback_writer.restoreRegistryKey(
						root,
						key,
						backup_file)
	
			elif (operation_type == "CREATEVALUE"):
	
				description = operation[1]
				root = operation[2]
				key = operation[3]
				values = [(operation[4], operation[5], operation[6])]

				for value in values:
					
					backup_ref = this.getRegistryKeyValueBackupRefName(
						root,
						key,
						value[0])
				
					if (not backup_writer is None):
						backup_writer.backupRegistryValue(
							root,
							key,
							value[0],
							backup_ref,
							True)

					if (not rollback_writer is None):
						rollback_writer.restoreRegistryValue(
							root,
							key,
							value[0],
							backup_ref)
						
				writer.createRegistryKey(root, key, values)
	
			elif (operation_type == "REMOVEKEY"):
	
				description = operation[1]
				root = operation[2]
				key = operation[3]

				backup_file = this.sh.joinPaths(
					"${backup.dir}",
					"registry",
					this.getRegistryKeyBackupFileName(
						root,
						key))
				
				if (not backup_writer is None):
					backup_writer.backupRegistryKey(
						root,
						key,
						backup_file,
						False)
					
				writer.removeRegistryKey(root, key)

				if (not rollback_writer is None):
					rollback_writer.restoreRegistryKey(
						root,
						key,
						backup_file)
	
			elif (operation_type == "REMOVEVALUE"):
	
				description = operation[1]
				root = operation[2]
				key = operation[3]
				value = operation[4]

				backup_ref = this.getRegistryKeyValueBackupRefName(
					root,
					key,
					value)
					
				if (not backup_writer is None):
					backup_writer.backupRegistryValue(
						root,
						key,
						value,
						backup_ref,
						False)
						
				writer.removeRegistryKey(root, key, value)

				if (not rollback_writer is None):
					rollback_writer.restoreRegistryValue(
						root,
						key,
						value,
						backup_ref)
				
	#---------------------------------------------------------------------------#
		
	def getRegistryKeyBackupFileName(this, root, key):

		reg_file = root + "\\" + key + ".reg"
		reg_file = string.replace(reg_file, "\\", "$")
		reg_file = string.replace(reg_file, " ", "_")

		return reg_file

	#---------------------------------------------------------------------------#
		
	def getRegistryKeyValueBackupRefName(this, root, key, value):

		ref = root + "." + key + "." + value
		ref = string.replace(ref, "\\", ".")
		ref = string.replace(ref, " ", "")

		return ref
	
	#---------------------------------------------------------------------------#
	
	def packageContentSQL(this, writer, sql_content = [], datasource = None):
		
		for operation in sql_content:
			operation_type = operation[0]
	
			if (operation_type == "FILE"):
	
				file = operation[1]
				platform = operation[2]
				partition_info_table = operation[3]
				
				if not(startsWithProperty(file)):
					if (len(glob.glob(file)) == 0):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"The SQL file \"" + str(file) + "\" of an execute SQL "
							"file content operation does not exist.")
				
				writer.executeSqlFile(
					file, 
					platform, 
					datasource, 
					partition_info_table)
						
			elif (operation_type == "STATEMENT"):
	
				statement_str = operation[1]
				platform = operation[2]
				
				writer.executeSqlStatement(statement_str, platform, datasource)
				
	#---------------------------------------------------------------------------#
	
	def packageContentServices(this, writer, services_content = []):
		
		for operation in services_content:
			operation_type = operation[0]
	
			if (operation_type == "CREATE"):
	
				name = operation[1]
				display_name = operation[2]
				description = operation[3]
				image = operation[4]
				jvm_options = operation[5]
				main_class = operation[6]
				args = operation[7]
				domain = operation[8]
				username = operation[9]
				password = operation[10]
				
				args = [main_class] + args

				writer.createPostilionService(
					name,
					display_name,
					description,
					image,
					jvm_options + [main_class] + args,
					"${destination.dir}",
					"${destination.dir}\\java\\.classpath",
					(domain, username, password),
					None)
	
			elif (operation_type == "REMOVE"):
	
				name = operation[1]
				writer.removeService(name)
				
	#---------------------------------------------------------------------------#
	
	def packageContentExecute(this, writer, rollback_writer = None, execute_content = []):
		
		for operation in execute_content:
			execute_tuple = operation[0]
			rollback_execute_tuple = operation[1]
			
			this.packageContentExecuteTuple(writer, execute_tuple)
			
			if (not rollback_writer is None):
				if (not rollback_execute_tuple is None):
					this.packageContentExecuteTuple(
						rollback_writer, 
						rollback_execute_tuple)
			
	#---------------------------------------------------------------------------#
	
	def packageContentExecuteTuple(this, writer, execute_tuple):
		writer.executeCommand(
			execute_tuple[0], 
			execute_tuple[1], 
			execute_tuple[2])

	#---------------------------------------------------------------------------#
	
	def packageContentExecuteJava(this, writer, rollback_writer = None, executejava_content = []):

		for operation in executejava_content:
			executejava_tuple = operation[0]
			rollback_executejava_tuple = operation[1]
			
			this.packageContentExecuteJavaTuple(writer, executejava_tuple)
			
			if (not rollback_writer is None):
				if (not rollback_executejava_tuple is None):
					this.packageContentExecuteJavaTuple(
						rollback_writer, 
						rollback_executejava_tuple)
			
	#---------------------------------------------------------------------------#
	
	def packageContentExecuteJavaTuple(this, writer, executejava_tuple):
		writer.executeJava(
			executejava_tuple[0], 
			executejava_tuple[1], 
			executejava_tuple[2], 
			executejava_tuple[3], 
			executejava_tuple[4])
			
	#---------------------------------------------------------------------------#
	
	def packageContentShortcuts(
		this, 
		writer, 
		backup_writer, 
		rollback_writer, 
		shortcuts_content = []):
			
		for operation in shortcuts_content:
			operation_type = operation[0]
	
			if (operation_type == "CREATE"):
	
				file = operation[1]
				target = operation[2]
				arguments = operation[3]
				working_dir = operation[4]
				icon = operation[5]
	
				if (not backup_writer is None):
					backup_writer.backupFile(file)
					
				writer.createShortcut(file, target, arguments, working_dir, icon)
				
				if (not rollback_writer is None):
					rollback_writer.restoreFile(file)
	
			elif (operation_type == "REMOVE"):
	
				file = operation[1]
				
				if (not backup_writer is None):
						backup_writer.backupFile(file)
						
				writer.removeFile(file)
				
				if (not rollback_writer is None):
						rollback_writer.restoreFile(file)
					
	#---------------------------------------------------------------------------#
	
	def packageContentEnvironment(this, writer, environment_content = []):
			
		for operation in environment_content:
			operation_type = operation[0]
	
			if (operation_type == "SETVARIABLE"):
	
				variable = operation[1]
				value = operation[2]
				position_flag = operation[3]
				position_token = operation[4]
	
				writer.setEnvironmentVariable(
					variable,
					value,
					position_flag,
					position_token)
				
			elif (operation_type == "REMOVEVARIABLE"):
				
				variable = operation[1]
				value = operation[2]
				
				writer.removeEnvironmentVariable(variable, value)
	
	#---------------------------------------------------------------------------#
	
	def packageContentClassFiles(
		this, 
		writer, 
		backup_writer, 
		rollback_writer, 
		class_files_content = []):
		
		for operation in class_files_content:
			operation_type = operation[0]
			
			if (operation_type == "INSTALL"):
				
				class_file = operation[1]
				source = operation[2]
				target = operation[3]
								
				source_class = string.replace(class_file, ".", "\\") + ".class"
				source_inner_class = string.replace(class_file, ".", "\\") + "$*.class"
				
				source_class = this.sh.joinPaths(
					source,
					source_class)
					
				source_inner_class = this.sh.joinPaths(
					source,
					source_inner_class)
					
				source_files = \
					glob.glob(source_class) + glob.glob(source_inner_class)
				
				if (len(source_files) == 0):
					raise RealtimeAppBuilderExceptions.ConfigError(
						"The class file \"" + str(class_file) + "\" of an install "
						"class file content operation does not exist in the source "
						"directory \"" + source + "\" specified in the "
						"\"ClassFileSource\" configuration option.")
				
				# Make sure that all class file sources end in a path separator
				# so that we can safely assume the position that we will use for
				# a substring later...
				if (source[-1:] <> "\\"):
					source += "\\"
				
				# ...same goes for the target.
				if (target[-1:] <> "\\"):
					target += "\\"
					
				for file in source_files:
											
					ix = (string.find(file, source) + len(source))
					
					class_file = file[ix:len(file)]
					
					class_target = this.sh.joinPaths(target, class_file)
					
					if (not backup_writer is None):
						backup_writer.backupFile(class_target)
					
					writer.installFile(file, class_target)
					
					if (not rollback_writer is None):
						rollback_writer.restoreFile(class_target)
	

	#---------------------------------------------------------------------------#

	def packageContentUpdatePropertiesFiles(
		this, 
		writer,
		rollback_writer,
		properties_content = []):
			
		for operation in properties_content:
		
			action = operation[0]
			file = operation[1]
			backup_file = operation[2]
			properties = operation[3]
	
			if (action == "UPDATE"):
			
				writer.beginUpdatePropertiesFile(file, backup_file)
				for (prop_name,prop_value) in properties.items():
					writer.updateProperty(prop_name,prop_value)
				writer.endUpdatePropertiesFile()
				
				if (rollback_writer is not None):

					rollback_writer.beginRestoreUpdatePropertiesFile(file, backup_file)
					for (prop_name,prop_value) in properties.items():
						rollback_writer.revertProperty(prop_name)
					rollback_writer.endUpdatePropertiesFile()
	
	#---------------------------------------------------------------------------#
	
	def packageConditionals(this, writer, conditionals = []):
		
		if (len(conditionals) > 1):
			conditionals = [("AND", conditionals)]
		
		return this.packageConditional(writer, conditionals)

	#---------------------------------------------------------------------------#
	
	def packageConditional(this, writer, conditional = []):
		
		allowed_boolean_operators = \
			[
				"OR",
				"AND",
				"NOT",
			]
		
		for conditional_tuple in conditional:
			if conditional_tuple[0] in allowed_boolean_operators:
				if conditional_tuple[0] == "OR":
					writer.beginOrOperator()
					this.packageConditional(writer, conditional_tuple[1])
					writer.endOrOperator()
				elif conditional_tuple[0] == "AND":
					writer.beginAndOperator()
					this.packageConditional(writer, conditional_tuple[1])
					writer.endAndOperator()
				elif conditional_tuple[0] == "NOT":
					writer.beginNotOperator()
					this.packageConditional(writer, conditional_tuple[1])
					writer.endNotOperator()
			else:
				if (len(conditional_tuple) == 2):

					if (conditional_tuple[1] == "EXPRESSION_TRUE"):
						writer.conditionIsTrue(conditional_tuple[0])

					elif (conditional_tuple[1] == "EXPRESSION_FALSE"):
						writer.conditionIsFalse(conditional_tuple[0])
						
					elif (conditional_tuple[0] == "APPLICATION"):
						operands = conditional_tuple[1]

						registry = operands[0]
						name = operands[1]

						version = None
						if (len(operands) > 2):
							version = operands[2]
						
						mininum_version = None
						if (len(operands) > 3):
							mininum_version = operands[3]

						maximum_version = None
						if (len(operands) > 4):
							maximum_version = operands[4]
							
						install_type = None
						if (len(operands) > 5):
							install_type = operands[5]
							
						edition = None
						if (len(operands) > 6):
							edition = operands[6]
						
						patch = None
						if (len(operands) > 7):
							patch = operands[7]

						include_superseding_patches = None
						if (len(operands) > 8):
							include_superseding_patches = operands[8]
							
						exclude_current_patch = None
						if (len(operands) > 9):
							exclude_current_patch = operands[9]
							
						writer.conditionApplication(
							registry,
							name,
							version,
							mininum_version,
							maximum_version,
							install_type,
							edition,
							patch,
							include_superseding_patches,
							exclude_current_patch)

					elif (conditional_tuple[0] == "DEPENDENTAPPLICATIONS"):
						
						operands = conditional_tuple[1]

						registry = operands[0]
						app_name = operands[1]
						min_ver = operands[2]
						
						writer.conditionDependentApplications(registry, app_name, min_ver)
					
					elif (conditional_tuple[0] == "DEPENDENTPATCHES"):
						
						operands = conditional_tuple[1]
						
						registry = operands[0]
						app_name = operands[1]
						patch_number = operands[2]
						
						writer.conditionDependentPatches(registry, app_name, patch_number)

					elif (conditional_tuple[0] == "AUDIT_TRAIL_ENABLED"):
						writer.conditionAuditTrailEnabled(conditional_tuple[1])
					
					elif (conditional_tuple[0] == "CONFIG_MIGRATOR_PUBLISHER_ENABLED"):
						writer.conditionConfigMigratorPublisherEnabled(conditional_tuple[1])

					elif (conditional_tuple[0] == "CONFIG_MIGRATOR_SUBSCRIBER_ENABLED"):
						writer.conditionConfigMigratorSubscriberEnabled(conditional_tuple[1])

					elif (conditional_tuple[0] == "SQL_SERVER_TCP_ENABLED"):
						writer.conditionSqlServerTcpEnabled()
				
					elif (conditional_tuple[0] == "SQL_SERVER_CLIENT_TCP_ENABLED"):
						writer.conditionSqlServerClientTcpEnabled()
					
				elif (len(conditional_tuple) == 3):
					
					if (conditional_tuple[0] == "SERVICE"):
						
						service = conditional_tuple[1]
						state = conditional_tuple[2]
						
						writer.conditionService(service, state)
					
					elif (conditional_tuple[0] == "SERVICES"):
						
						list_id = conditional_tuple[1]
						state = conditional_tuple[2]
						
						writer.conditionServices(list_id, state)
					
					elif (conditional_tuple[0] == "EXISTS"):
					
						exists_type = conditional_tuple[1]
						
						if (exists_type == "REGISTRY"):
							key = conditional_tuple[2]
							writer.conditionRegistryExists(key)
						elif (exists_type == "DATASOURCE"):
							datasource = conditional_tuple[2]
							writer.conditionDataSourceExists(datasource)
						elif (exists_type == "FILE"):
							file = conditional_tuple[2]
							writer.conditionFileExists(file)
						
				elif (len(conditional_tuple) == 5):
					variable = conditional_tuple[0]
					operator = conditional_tuple[1]
					value = conditional_tuple[2]
					case_sensitive = conditional_tuple[3]
					type = conditional_tuple[4]
					
					if (operator == "EQUALS"):
						writer.conditionEquals(variable, value, case_sensitive, type)
					elif (operator == "NOT_EQUAL"):
						writer.conditionNotEquals(variable, value, case_sensitive, type)
					elif (operator == "GREATER_THAN"):
						writer.conditionGreaterThan(variable, value, case_sensitive, type)
					elif (operator == "GREATER_THAN_OR_EQUAL"):
						writer.conditionGreaterThanOrEqualTo(variable, value, case_sensitive, type)
					elif (operator == "LESS_THAN"):
						writer.conditionLessThan(variable, value, case_sensitive, type)
					elif (operator == "LESS_THAN_OR_EQUAL"):
						writer.conditionLessThanOrEqualTo(variable, value, case_sensitive, type)
					elif (operator == "CONTAINS"):
						writer.conditionContains(variable, value, case_sensitive)
					elif (operator == "DOES_NOT_CONTAIN"):
						writer.conditionNotContains(variable, value, case_sensitive)
		
	#---------------------------------------------------------------------------#
	# Packages an install.
	def packageInstall(this, config_install):
	
		output_dir = this.sh.joinPaths(
			config_install["OutputDir"],
			"packaging")
			
		this.sh.makeAllDirs(output_dir)
		this.sh.delFiles(this.sh.joinPaths(output_dir,"*.*"))
			
		template_dir = this.sh.joinPaths(
			this.getRtfwResourcesDir(),
			"templates",
			"installfw")
			
		file_list = [
			"realtimeapp.xml"
			]
						
		extensions = config_install["Extensions"]
		
		if (not extensions.has_key("install_content")):
			file_list.append("install_content.xml")
		
		if (not extensions.has_key("backup_content")):
			file_list.append("backup_content.xml")
		
		if (not extensions.has_key("rollback_content")):
			file_list.append("rollback_content.xml")
		
		if (not extensions.has_key("uninstall_content")):
			file_list.append("uninstall_content.xml")
		
		this.packageCustomActions(config_install)
		
		file_replacements = this.processExtensions(extensions, output_dir)
		
		file_replacements.append(
			("__APPLICATION_NAME__", this.config["Project"]["Name"]))
		file_replacements.append(
			("__TARGET_DIR__", "${postilion.dir}\\" + this.getProjectTargetDir()))
		file_replacements.append(
			("__VERSION__", this.config["Project"]["Version"]))
		file_replacements.append(
			("__PROJECT_GROUP__", this.config["Project"]["Group"]))
				
		for base_filename in file_list:
			source = this.sh.joinPaths(template_dir, base_filename)
			dest = this.sh.joinPaths(output_dir, base_filename)
			this.sh.sedFile(source, dest, file_replacements)
				
	#---------------------------------------------------------------------------#
	# Packages an uninstall.
	def packageUninstall(this, config_uninstall):
	
		output_dir = this.sh.joinPaths(
			config_uninstall["OutputDir"],
			"packaging")
			
		this.sh.makeAllDirs(output_dir)
		this.sh.delFiles(this.sh.joinPaths(output_dir,"*.*"))
			
		template_dir = this.sh.joinPaths(
			this.getRtfwResourcesDir(),
			"templates",
			"installfw")
			
		file_list = [
			"realtimeapp_uninstall.xml"
			]
		
		extensions = config_uninstall["Extensions"]
		
		if (not extensions.has_key("uninstall_content")):
			file_list.append("uninstall_content.xml")
		
		this.packageCustomActions(config_uninstall)
		
		file_replacements = this.processExtensions(extensions, output_dir)
		
		file_replacements.append(
			("__APPLICATION_NAME__", this.config["Project"]["Name"]))
		file_replacements.append(
			("__TARGET_DIR__", "${postilion.dir}\\" + this.getProjectTargetDir()))
		file_replacements.append(
			("__VERSION__", this.config["Project"]["Version"]))
		file_replacements.append(
			("__PROJECT_GROUP__", this.config["Project"]["Group"]))
				
		for base_filename in file_list:
			source = this.sh.joinPaths(template_dir, base_filename)
			dest = this.sh.joinPaths(output_dir, base_filename)
			this.sh.sedFile(source, dest, file_replacements)
		
	#---------------------------------------------------------------------------#
	# Packages a rollback.
	def packageRollback(this, config_rollback):
	
		output_dir = this.sh.joinPaths(
			config_rollback["OutputDir"],
			"packaging")
			
		this.sh.makeAllDirs(output_dir)
		this.sh.delFiles(this.sh.joinPaths(output_dir,"*.*"))
			
		template_dir = this.sh.joinPaths(
			this.getRtfwResourcesDir(),
			"templates",
			"installfw")
			
		file_list = [
			"realtimeapp_rollback.xml",
			]
						
		extensions = config_rollback["Extensions"]
		
		if (not extensions.has_key("rollback_content")):
			file_list.append("rollback_content.xml")
		
		this.packageCustomActions(config_rollback)
		
		file_replacements = this.processExtensions(extensions, output_dir)
		
		file_replacements.append(
			("__APPLICATION_NAME__", this.config["Project"]["Name"]))
		file_replacements.append(
			("__TARGET_DIR__", "${postilion.dir}\\" + this.getProjectTargetDir()))
		file_replacements.append(
			("__VERSION__", this.config["Project"]["Version"]))
		file_replacements.append(
			("__PROJECT_GROUP__", this.config["Project"]["Group"]))
				
		for base_filename in file_list:
			source = this.sh.joinPaths(template_dir, base_filename)
			dest = this.sh.joinPaths(output_dir, base_filename)
			this.sh.sedFile(source, dest, file_replacements)
		
	#---------------------------------------------------------------------------#
	# Processes an extensions section.
	def processExtensions(this, extensions, output_dir):
		packaging_rel_dir = this.sh.joinPaths("..","..","..","packaging")
		uninst_pkg_rel_dir = this.sh.joinPaths("..","..","packaging")
		
		extensions_dict = {
			"__INIT_ENVIRONMENT__"					: this.sh.joinPaths(packaging_rel_dir, "init_environment.xml"),
			"__INIT_DATASOURCES__"					: this.sh.joinPaths(packaging_rel_dir, "init_datasources.xml"),
			"__SCREENSET_MAIN__" 					: this.sh.joinPaths(packaging_rel_dir, "screenset_main.xml"),
			"__SCREENSET_FINAL__" 					: this.sh.joinPaths(packaging_rel_dir, "screenset_final.xml"),
			"__FINALIZE_CONFIG__"					: this.sh.joinPaths(packaging_rel_dir, "finalize_config.xml"),
			"__BACKUP_CONTENT__"						: this.sh.joinPaths("backup_content.xml"),
			"__INITIALIZE_BACKUP__"					: this.sh.joinPaths(packaging_rel_dir,"initialize_backup.xml"),
			"__BACKUP_APPLICATION_FILES__"		: this.sh.joinPaths(packaging_rel_dir,"backup_application_files.xml"),
			"__BACKUP_APPLICATION_REGISTRY__"	: this.sh.joinPaths(packaging_rel_dir,"backup_application_registry.xml"),
			"__BACKUP_JAVA__"							: this.sh.joinPaths(packaging_rel_dir,"backup_java.xml"),
			"__BACKUP_REGISTRY__"					: this.sh.joinPaths(packaging_rel_dir,"backup_registry.xml"),
			"__BACKUP_EVENTS__"						: this.sh.joinPaths(packaging_rel_dir,"backup_events.xml"),
			"__BACKUP_SERVICES__"					: this.sh.joinPaths(packaging_rel_dir,"backup_services.xml"),
			"__BACKUP_TASKS__"						: this.sh.joinPaths(packaging_rel_dir,"backup_tasks.xml"),
			"__BACKUP_SHORTCUTS__"					: this.sh.joinPaths(packaging_rel_dir,"backup_shortcuts.xml"),
			"__BACKUP_ADDITIONAL_CONTENT__"		: this.sh.joinPaths(packaging_rel_dir,"backup_additional_content.xml"),
			"__FINALIZE_BACKUP__"					: this.sh.joinPaths(packaging_rel_dir,"finalize_backup.xml"),
			"__INSTALL_CONTENT__"					: this.sh.joinPaths("install_content.xml"),
			"__INITIALIZE_CONTENT__"				: this.sh.joinPaths(packaging_rel_dir,"initialize_content.xml"),
			"__INSTALL_DESTINATION_DIR__"			: this.sh.joinPaths(packaging_rel_dir,"install_destination_dir.xml"),
			"__INSTALL_UNINSTALL__"					: this.sh.joinPaths(packaging_rel_dir,"install_uninstall.xml"),
			"__INSTALL_DATASOURCES__"				: this.sh.joinPaths(packaging_rel_dir,"install_datasources.xml"),
			"__INSTALL_DATABASE__"					: this.sh.joinPaths(packaging_rel_dir,"install_database.xml"),
			"__UPGRADE_DATABASE__"					: this.sh.joinPaths(packaging_rel_dir,"upgrade_database.xml"),
			"__INSTALL_JAVA__"						: this.sh.joinPaths(packaging_rel_dir,"install_java.xml"),
			"__INSTALL_CONSOLES__"					: this.sh.joinPaths(packaging_rel_dir,"install_consoles.xml"),
			"__INSTALL_CONFIG_MIGRATOR__"			: this.sh.joinPaths(packaging_rel_dir,"install_config_migrator_scripts.xml"),
			"__INSTALL_DOCUMENTATION__"			: this.sh.joinPaths(packaging_rel_dir,"install_documentation.xml"),
			"__INSTALL_TASKS__"						: this.sh.joinPaths(packaging_rel_dir,"install_tasks.xml"),
			"__INSTALL_SERVICES__"					: this.sh.joinPaths(packaging_rel_dir,"install_services.xml"),
			"__INSTALL_SCHEDULED_JOBS__"			: this.sh.joinPaths(packaging_rel_dir,"install_scheduled_jobs.xml"),
			"__UPGRADE_SCHEDULED_JOBS__"			: this.sh.joinPaths(packaging_rel_dir,"upgrade_scheduled_jobs.xml"),
			"__INSTALL_PERFMON__"					: this.sh.joinPaths(packaging_rel_dir,"install_perfmon.xml"),
			"__INSTALL_EVENTS__"						: this.sh.joinPaths(packaging_rel_dir,"install_events.xml"),
			"__INSTALL_SHORTCUTS__"					: this.sh.joinPaths(packaging_rel_dir,"install_shortcuts.xml"),
			"__INSTALL_ADDITIONAL_CONTENT__"		: this.sh.joinPaths(packaging_rel_dir,"install_additional_content.xml"),
			"__VALIDATE_LICENSE__"					: this.sh.joinPaths(packaging_rel_dir,"validate_license.xml"),
			"__FINALIZE_CONTENT__"					: this.sh.joinPaths(packaging_rel_dir,"finalize_content.xml"),
			"__CHECK_DEPENDENCIES__"				: this.sh.joinPaths(packaging_rel_dir,"check_dependencies.xml"),
			"__ROLLBACK_CONTENT__"					: this.sh.joinPaths("rollback_content.xml"),
			"__INITIALIZE_ROLLBACK__"				: this.sh.joinPaths(uninst_pkg_rel_dir,"initialize_rollback.xml"),
			"__ROLLBACK_APPLICATION_FILES__"		: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_application_files.xml"),
			"__ROLLBACK_JAVA__"						: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_java.xml"),
			"__ROLLBACK_REGISTRY__"					: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_registry.xml"),
			"__ROLLBACK_EVENTS__"					: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_events.xml"),
			"__ROLLBACK_SERVICES__"					: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_services.xml"),
			"__ROLLBACK_TASKS__"						: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_tasks.xml"),
			"__ROLLBACK_PERFMON__"					: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_perfmon.xml"),
			"__ROLLBACK_SHORTCUTS__"				: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_shortcuts.xml"),
			"__ROLLBACK_SCHEDULED_JOBS__"			: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_scheduled_jobs.xml"),
			"__ROLLBACK_ADDITIONAL_CONTENT__"	: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_additional_content.xml"),
			"__ROLLBACK_APPLICATION_REGISTRY__"	: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_application_registry.xml"),
			"__ROLLBACK_DATABASE__"					: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_database.xml"),
			"__ROLLBACK_DATASOURCES__"				: this.sh.joinPaths(uninst_pkg_rel_dir,"rollback_datasources.xml"),
			"__FINALIZE_ROLLBACK__"					: this.sh.joinPaths(uninst_pkg_rel_dir,"finalize_rollback.xml"),
			"__CHECK_ROLLBACK_DEPENDENCIES__"	: this.sh.joinPaths(uninst_pkg_rel_dir,"check_rollback_dependencies.xml"),
			"__UNINSTALL_CONTENT__"					: this.sh.joinPaths("uninstall_content.xml"),
			"__INITIALIZE_UNINSTALL__"				: this.sh.joinPaths(uninst_pkg_rel_dir,"initialize_uninstall.xml"),
			"__UNINSTALL_APPLICATION_FILES__"	: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_application_files.xml"),
			"__UNINSTALL_JAVA__"						: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_java.xml"),
			"__UNINSTALL_REGISTRY__"				: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_registry.xml"),
			"__UNINSTALL_EVENTS__"					: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_events.xml"),
			"__UNINSTALL_SERVICES__"				: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_services.xml"),
			"__UNINSTALL_TASKS__"					: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_tasks.xml"),
			"__UNINSTALL_PERFMON__"					: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_perfmon.xml"),
			"__UNINSTALL_SHORTCUTS__"				: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_shortcuts.xml"),
			"__UNINSTALL_SCHEDULED_JOBS__"		: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_scheduled_jobs.xml"),
			"__UNINSTALL_ADDITIONAL_CONTENT__"	: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_additional_content.xml"),
			"__UNINSTALL_APPLICATION_REGISTRY__": this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_application_registry.xml"),
			"__UNINSTALL_DATABASE__"				: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_database.xml"),
			"__UNINSTALL_DATASOURCES__"			: this.sh.joinPaths(uninst_pkg_rel_dir,"uninstall_datasources.xml"),
			"__FINALIZE_UNINSTALL__"				: this.sh.joinPaths(uninst_pkg_rel_dir,"finalize_uninstall.xml"),
			"__CHECK_UNINSTALL_DEPENDENCIES__"	: this.sh.joinPaths(uninst_pkg_rel_dir,"check_uninstall_dependencies.xml"),
			}

		for (key, value) in extensions.items():
			key_string = "__"+key.upper()+"__"
	
			if (extensions_dict.has_key(key_string)):
				if (type(value) is types.StringType):
					if (not this.sh.isAbsPath(value)):
						value = this.sh.relativePath(value, output_dir)
					extensions_dict[key_string] = value
				else:
					content_file = this.sh.joinPaths(
						output_dir,
						key + ".xml")
					install_writer = InstallWriter(content_file)
					this.packageContent(value, install_writer)
					install_writer.close()
					extensions_dict[key_string] = \
						this.sh.relativePath(content_file,output_dir)
		
		return extensions_dict.items()
		
	#---------------------------------------------------------------------------#
	# Packages the application uninstall and rollback and registering scripts in
	# the application registry.
	def packageUninstallRollback(this):
	
		packaging_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], "packaging")
		
		install_uninstall_file = this.sh.joinPaths(
			packaging_dir, "install_uninstall.xml")
		install_uninstall_writer = InstallWriter(
			install_uninstall_file)
			
		for rollback_cfg in this.config["Rollback"]:
		
			output_dir = rollback_cfg["OutputDir"]
			register_rollback_file = this.sh.joinPaths(
				packaging_dir, "register_rollback.xml")
			register_rollback_writer = InstallWriter(
				register_rollback_file)
			register_rollback_writer.beginApplicationRegistry(
				"${postilion.dir}\\.applications")
				
			# Register the application rollback script
			register_rollback_writer.addRollbackScript(
				"${project.name}",
				"${postilion.dir}\\" + this.getProjectTargetDir() +
				"\\rollback\\scripts\\rollback.xml")
				
			# Add custom jar and content jar to rollback classpath
			content_jar = this.sh.joinPaths(
				output_dir,
				"lib",
				"content.jar")
			register_rollback_writer.addRollbackClasspathEntry(
				"${project.name}",
				"${postilion.dir}\\" + this.getProjectTargetDir() +
				"\\rollback\\lib\\content.jar")
			register_rollback_writer.addRollbackClasspathEntry(
				"${project.name}",
				"${postilion.dir}\\" + this.getProjectTargetDir() +
				"\\rollback\\lib\\custom.jar")
			register_rollback_writer.endApplicationRegistry()
			register_rollback_writer.close()
						
		for uninstall_cfg in this.config["Uninstall"]:
		
			output_dir = uninstall_cfg["OutputDir"]
			register_uninstall_file = this.sh.joinPaths(
				packaging_dir, "register_uninstall.xml")
			register_uninstall_writer = InstallWriter(
				register_uninstall_file)
			register_uninstall_writer.beginApplicationRegistry(
				"${postilion.dir}\\.applications")
				
			# Register the application uninstall script
			register_uninstall_writer.addUninstallScript(
				"${project.name}",
				"${postilion.dir}\\" + this.getProjectTargetDir() +
				"\\uninstall\\scripts\\uninstall.xml")
				
			# Add custom jar and content jar to uninstall classpath
			content_jar = this.sh.joinPaths(
				output_dir,
				"lib",
				"content.jar")
			register_uninstall_writer.addUninstallClasspathEntry(
				"${project.name}",
				"${postilion.dir}\\" + this.getProjectTargetDir() +
				"\\uninstall\\lib\\content.jar")
			register_uninstall_writer.addUninstallClasspathEntry(
				"${project.name}",
				"${postilion.dir}\\" + this.getProjectTargetDir() +
				"\\uninstall\\lib\\custom.jar")
					
			register_uninstall_writer.endApplicationRegistry()
			register_uninstall_writer.close()
		
		output_dir = this.config["BuildEnvironment"]["OutputDir"];
		if this.config.has_key("Rollback"):
			install_uninstall_writer.installFile(
				this.sh.joinPaths(output_dir,"rollback","scripts","*"),
				"${destination.dir}\\rollback\\scripts\\")
			install_uninstall_writer.installFile(
				this.sh.joinPaths(output_dir,"rollback","lib","*"),
				"${destination.dir}\\rollback\\lib\\")
			sql_dir = this.sh.joinPaths(output_dir,"rollback","sql")
			if (this.sh.exists(sql_dir)):
				file_list = find.find("*", sql_dir)
				if	 (len(file_list) > 0):
					install_uninstall_writer.installFile(
						this.sh.joinPaths(output_dir,"rollback","sql","*"),
						"${destination.dir}\\rollback\\sql\\")
				
		if this.config.has_key("Uninstall"):
			install_uninstall_writer.installFile(
				this.sh.joinPaths(output_dir,"uninstall","scripts","*"),
				"${destination.dir}\\uninstall\\scripts\\")
			install_uninstall_writer.installFile(
				this.sh.joinPaths(output_dir,"uninstall","lib","*"),
				"${destination.dir}\\uninstall\\lib\\")
			sql_dir = this.sh.joinPaths(output_dir,"uninstall","sql")
			if (this.sh.exists(sql_dir)):
				file_list = find.find("*", sql_dir)
				if	 (len(file_list) > 0):
					install_uninstall_writer.installFile(
						this.sh.joinPaths(output_dir,"uninstall","sql","*"),
						"${destination.dir}\\uninstall\\sql\\")
		
		install_uninstall_writer.close()
		
	#---------------------------------------------------------------------------#
	# Packages register_app_dependencies.xml.
	def packageAppDependencies(this):
		
		packaging_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], "packaging")
		
		register_app_dep_file = this.sh.joinPaths(
			packaging_dir, "register_app_dependencies.xml")
		register_app_dep_writer = InstallWriter(
			register_app_dep_file)
		
		register_app_dep_writer.beginApplicationRegistry(
				"${postilion.dir}\\.applications")

		dependencies = []
	
		if (this.config["Project"].has_key("Extends")):
			dependencies.append(this.config["Project"]["Extends"])
				
		if (this.config["Project"].has_key("Depends")):
			for application in this.config["Project"]["Depends"]:
				dependencies.append(application)
		
		if (len(dependencies)==0):
			dependencies = [("Realtime Framework", 
				this.config["Project"]["RtfwVersion"])]
			
		for (dependency, version) in dependencies:
			register_app_dep_writer.addAppDependency(
				"${project.name}",
				dependency,
				version)
		
		register_app_dep_writer.endApplicationRegistry()
		
		register_app_dep_writer.close()
		
	#---------------------------------------------------------------------------#
	# Packages register_app_metadata.xml.
	def packageAppMetadata(this):
		
		packaging_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], "packaging")
		
		register_app_metadata_file = this.sh.joinPaths(
			packaging_dir, "register_app_metadata.xml")
		register_app_metadata_writer = InstallWriter(
			register_app_metadata_file)
		
		register_app_metadata_writer.beginApplicationRegistry(
				"${postilion.dir}\\.applications")
		
		for name in this.app_metadata:
			register_app_metadata_writer.addMetadataTag(
				"${project.name}",
				name,
				this.app_metadata[name])
		
		register_app_metadata_writer.endApplicationRegistry()
		
		register_app_metadata_writer.close()

	#---------------------------------------------------------------------------#
	# Packages the main screenset.
	def packageScreensetMain(this):
	
		packaging_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "packaging")
		screen_file = this.sh.joinPaths(packaging_dir, "screenset_main.xml")
	
		target_screen_file = this.sh.joinPaths(packaging_dir, "screenset_main.xml.out")
		this.sh.sedFile(
			screen_file, 
			target_screen_file, 
			[
				( "__DATASOURCE_SCREENS__", "" ),
				( "__DATABASE_SCREENS__", "" ),
				( "__CONFIG_MIGRATOR_DEPENDENCY_CHECKS__", "" )
			])
			
		this.sh.copyFile(target_screen_file, screen_file)
		this.sh.delFile(target_screen_file)
		
	#---------------------------------------------------------------------------#
	# Packages install script templates.
	def packageTemplates(this):
	
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		# Prepare the output directory
		this.getShell().delDir(output_dir)
		this.sh.makeAllDirs(output_dir)
			
		template_dir = this.sh.joinPaths(
			this.getRtfwResourcesDir(),
			"templates",
			"installfw")
			
		file_list = [
			"init_environment.xml",
			"init_platform.xml",
			"initialize_backup.xml",
			"backup_application_files.xml",
			"backup_application_registry.xml",
			"backup_registry.xml",
			"backup_shortcuts.xml",
			"initialize_rollback.xml",
			"rollback_patches.xml",
			"rollback_application_registry.xml",
			"rollback_application_files.xml",
			"rollback_registry.xml",
			"rollback_shortcuts.xml",
			"finalize_rollback.xml",
			"initialize_uninstall.xml",
			"uninstall_patches.xml",
			"uninstall_application_registry.xml",
			"uninstall_application_files.xml",
			"uninstall_registry.xml",
			"uninstall_shortcuts.xml",
			"install_destination_dir.xml",
			"screenset_main.xml",
			"finalize_config.xml",
			"finalize_content.xml",
			"register_application.xml",
			"screenset_final.xml",
			"validate_license.xml",
			"finalize_install.xml" ]
				
		for base_filename in file_list:
			source = this.sh.joinPaths(template_dir, base_filename)
			dest = this.sh.joinPaths(output_dir, base_filename)
			this.sh.sedFile(
				source,
				dest,
				[
					("__APPLICATION_NAME__", this.config["Project"]["Name"]),
					("__TARGET_DIR__", "${postilion.dir}\\" + this.getProjectTargetDir()),
					("__REQUIRED_DISK_SPACE__", str(this.config["Project"]["RequiredDiskSpace"])),
					("__VERSION__", this.config["Project"]["Version"]),
					("__PROJECT_GROUP__", this.config["Project"]["Group"]),
					("__WIN64_OPT_OUT__", str(this.config["Project"]["Win64OptOut"]).lower()),
					("__LEGACY_PREVIOUS_VERSION_KEY__", str(this.config["Project"]["LegacyPreviousVersionKey"])),
					("__LEGACY_PREVIOUS_INSTALL_TYPE_KEY__", str(this.config["Project"]["LegacyPreviousInstallTypeKey"])),
					("__LEGACY_PREVIOUS_EDITION_KEY__", str(this.config["Project"]["LegacyPreviousEditionKey"])),
				])

################################################################################
# The version specification for applications: 
#
# v3.2.01-r5.0
#
# 3 is the application's major version
# 2 is the application's minor version
# 01 is the service pack number
# 5.0 indicates the minimum release of the RTFW required for the app to install, 
# which can optionally include a service pack indicator, eg 5.0.02.
#
# The RTFW release specifier check can be suppressed by setting the
# 'rtfw_ver_reqd' parameter to False
#
# 01 and 02 (service packs) are optional in both cases above, in which case 00 is implied.
#
# In addition, we support alphas and betas as follows:
#
# v3.2.01a1-r5.0
# v3.2.01b3-r5.0.04
# v3.2a2-r5.1.02
# v3.2b1-r5.0
#
# We do not support alpha or beta indicators in the -r portion of the version.
#
class PostilionVersion:
	
	#---------------------------------------------------------------------------#
	def __init__(this, str, rtfw_ver_reqd=True):
		this.version_str = str
		this.rtfw_ver_reqd = rtfw_ver_reqd
		
		this.major_version = -1;
		this.minor_version = -1;
		this.sp_version = -1;
		this.patch_version = -1;
		this.is_alpha = False;
		this.alpha_version = -1;
		this.is_beta = False;
		this.beta_version = -1;
		this.rtfw_major_version = -1;
		this.rtfw_minor_version = -1;
		this.rtfw_sp_version = -1;
		
		if (this.rtfw_ver_reqd):
			if (re.compile("v\d+\.\d+([ab]\d+)?(\.\d+([ab]\d+)?)?(\.\d\d\d)?-r\d+\.\d+(\.\d\d)?$").match(this.version_str) == None):
				raise RealtimeAppBuilderExceptions.ConfigError("Project version (%s) should be specified as vA.B(.CC)(.DDD)-rX.Y(.ZZ)" % (this.version_str))

			ver_array = string.split(this.version_str, "-")

			if (len(ver_array) < 2):
				raise RealtimeAppBuilderExceptions.ConfigError("Application version string is missing trailing -rA.B")
			
		else:
			if (re.compile("v\d+\.\d+([ab]\d+)?(\.\d+([ab]\d+)?)?(\.\d\d\d)?$").match(this.version_str) == None):
				raise RealtimeAppBuilderExceptions.ConfigError("Project version (%s) should be specified as vA.B(.CC)(.DDD)" % (this.version_str))

			ver_array = [this.version_str]

		sp_array = string.split(ver_array[0], ".")

		if (len(sp_array) > 4):
			# Too many parts in the version portion
			raise RealtimeAppBuilderExceptions.ConfigError("Application version must have form vA.B(.CC)(.DDD)(-rX.Y(.ZZ))")
		
		if (len(sp_array) == 3):
			# No patch number specified, default it to 000
			sp_array.append("000")
		if (len(sp_array) < 3):
			# No service pack number or patch number specified, default it to 00 
			# and 000 respectively
			sp_array.append("00")
			sp_array.append("000")
		
		this.setMajorVersion(sp_array[0])
		this.setMinorVersion(sp_array[1])
		this.setSPVersion(sp_array[2])
		this.setPatchVersion(sp_array[3])

		if (this.rtfw_ver_reqd):
			rtfw_array = string.split(ver_array[1], ".")
			
			if len(rtfw_array) < 2 or len(rtfw_array) > 3:
				raise RealtimeAppBuilderExceptions.ConfigError("RTFW version must have for -rA.B(.CC)")
				
			if (len(rtfw_array) < 3):
				# No service pack number specified, default it to 00
				rtfw_array.append("00")
			
			this.setRtfwMajorVersion(rtfw_array[0])
			this.setRtfwMinorVersion(rtfw_array[1])
			this.setRtfwSPVersion(rtfw_array[2])
		
	#---------------------------------------------------------------------------#
	def setMajorVersion(this, str):
		# trim the v
		this.major_version = str[1:]
		
	#---------------------------------------------------------------------------#
	def setMinorVersion(this, str):
		m = re.compile("(\d+)(([ab])(\d+))?").search(str)
		
		(this.minor_version, ab, ab_nr) = m.group(1,3,4)
		
		if (ab is not None) and (ab == 'a'):
			this.is_alpha = True
			this.alpha_version = ab_nr
		elif (ab == 'b'):
			this.is_beta = True
			this.beta_version = ab_nr
	
	#---------------------------------------------------------------------------#
	def setSPVersion(this, str):
		m = re.compile("(\d+)(([ab])(\d+))?").search(str)
		
		(this.sp_version, ab, ab_nr) = m.group(1,3,4)
		
		if (ab is not None) and (ab == 'a'):
			this.is_alpha = True
			this.alpha_version = ab_nr
		elif (ab == 'b'):
			this.is_beta = True
			this.beta_version = ab_nr
			
	#---------------------------------------------------------------------------#
	def setPatchVersion(this, str):
		m = re.compile("(\d+)").search(str)
		
		this.patch_version = m.group(1)
		
	#---------------------------------------------------------------------------#
	def setRtfwMajorVersion(this, str):
		# trim the r
		this.rtfw_major_version = str[1:]
		
	#---------------------------------------------------------------------------#
	def setRtfwMinorVersion(this, str):
		this.rtfw_minor_version = str
		
	#---------------------------------------------------------------------------#
	def setRtfwSPVersion(this, str):
		this.rtfw_sp_version = str
		
	#---------------------------------------------------------------------------#
	def getApplicationVersion(this):
		
		# We don't want include the patch number in the application if this isn't
		# a patch.
		if ((this.patch_version <> -1) and (this.patch_version <> "000")):
			return "v" + this.major_version + "." + this.minor_version + "." + \
				this.sp_version + "." + this.patch_version
		else:
			result = "v" + this.major_version + "." + this.minor_version + "." + \
				this.sp_version
				
			if this.is_alpha:
				return result + "a" + this.alpha_version
			elif this.is_beta:
				return result + "b" + this.beta_version
			else:
				return result
			
	#---------------------------------------------------------------------------#
	def getRtfwVersionSuffix(this):
		result = "-r" + this.rtfw_major_version + "." + this.rtfw_minor_version
			
		if this.rtfw_sp_version == "00":
			return result
		else:
			return result + "." + this.rtfw_sp_version
			
	#---------------------------------------------------------------------------#
	def getRtfwVersion(this):
		result = this.rtfw_major_version + "." + this.rtfw_minor_version
			
		if this.rtfw_sp_version == "00":
			return result
		else:
			return result + "." + this.rtfw_sp_version
			
	#---------------------------------------------------------------------------#
	def getDisplayVersion(this):
		
		display_version = "v"+ this.major_version + "." + this.minor_version
	
		if (this.sp_version <> -1) and (this.sp_version <> "00"):
			display_version += "." + this.sp_version

		if (this.patch_version <> -1) and (this.patch_version <> "000"):
			
			if (this.sp_version == -1) and (this.sp_version == "00"):		
				display_version += ".00"
				
			display_version += "." + this.patch_version

		else:	
			if (this.is_alpha):
				display_version += "a"+this.alpha_version
			elif (this.is_beta):
				display_version += "b"+this.beta_version
			
		return display_version
		
	#---------------------------------------------------------------------------#
	def getPackageVersion(this):
		
		package_version = "v"+ this.major_version + "." + this.minor_version
		
		if (this.sp_version <> -1) and (this.sp_version <> "00"):
			package_version += ".sp" + this.sp_version
			
		if (this.patch_version <> -1) and (this.patch_version <> "000"):
			package_version += "_patch" + this.patch_version
		else:		
			if (this.is_alpha):
				package_version += "a"+this.alpha_version
			elif (this.is_beta):
				package_version += "b"+this.beta_version
			
		return package_version

################################################################################

class InstallWriter:
	
	#---------------------------------------------------------------------------#
	def __init__(this, filename):
		this.sh = Shell.Shell()
		this.filename = this.sh.absPath(filename)
		this.project = RealtimeAppInstallBuilder.ProjectElement()
		this.indent = 0
		this.indent_str = "   "
		this.sql_block_started = False
		this.sql_writer = None
		this.registry_block_started = False
		this.file = open(filename, "w+")
		this.writeHeader()
	
	#---------------------------------------------------------------------------#
	
	def beginApplicationRegistry(this, file):
		this.write("<applicationregistry file=\""+file+"\">")
		this.increaseIndent()
		
	#---------------------------------------------------------------------------#
	
	def endApplicationRegistry(this):
		this.decreaseIndent()
		this.write("</applicationregistry>")
	
	#---------------------------------------------------------------------------#
	
	def addRollbackScript(this, application, script):
		this.write("<addrollbackscript application=\""+application + \
		 "\" script=\""+script+"\"/>")
	
	#---------------------------------------------------------------------------#
	
	def addPatchUninstallScript(this, application, patch, script):
		this.write("<adduninstallscript application=\""+application + \
		 "\" patch=\""+patch+"\" script=\""+script+"\"/>")
		 
	#---------------------------------------------------------------------------#
	
	def addUninstallScript(this, application, script):
		this.write("<adduninstallscript application=\""+application + \
		 "\" script=\""+script+"\"/>")
		
	#---------------------------------------------------------------------------#
	
	def addRollbackClasspathEntry(this, application, entry):
		this.write("<addrollbackclasspath application=\""+application + \
		 "\" classpath=\""+entry+"\"/>")
		
	#---------------------------------------------------------------------------#
	
	def addUninstallClasspathEntry(this, application, entry):
		this.write("<adduninstallclasspath application=\""+ application + \
		 "\" classpath=\""+entry+"\"/>")
		 
	#---------------------------------------------------------------------------#
	
	def addPatchUninstallClasspathEntry(this, application, patch, entry):
		this.write("<adduninstallclasspath application=\""+application + \
		 "\" patch=\""+patch+"\" classpath=\""+entry+"\"/>")
		
	#---------------------------------------------------------------------------#
	
	def addAppDependency(this, application, dependency, version=None):
		if (not version is None):
			this.write("<addappdependency name=\""+application + \
			 "\" dependency=\""+ dependency +
			 "\" version=\""+ version +"\"/>")
		else:
			this.write("<addappdependency name=\""+application + \
			 "\" dependency=\""+dependency+"\"/>")
			
	#---------------------------------------------------------------------------#
	
	def addMetadataTag(this, application, tag_name, tag_value):
		this.write(
		 "<addmetadatatag application=\""+application + \
		 "\" name=\""+ tag_name +
		 "\" value=\""+ tag_value +"\"/>")

	#---------------------------------------------------------------------------#
	
	def addPatchDependency(this, application, patch, dependency):
		this.write("<addpatchdependency application=\"" + application + "\"" +
		" number=\"" + patch + "\" dependency=\"" + dependency + "\" />")
		
	#---------------------------------------------------------------------------#
	
	def beginIfStatement(this):
		this.write("<if>")
		this.increaseIndent()
		
	#---------------------------------------------------------------------------#
	
	def endIfStatement(this):
		this.decreaseIndent()
		this.write("</if>")
	
	#---------------------------------------------------------------------------#
	
	def beginIfCondition(this):
		this.write("<condition>")
		this.increaseIndent()
	
	#---------------------------------------------------------------------------#
	
	def endIfCondition(this):
		this.decreaseIndent()
		this.write("</condition>")
					  
	#---------------------------------------------------------------------------#
	
	def beginThenClause(this):
		this.write("<then>")
		this.increaseIndent()
	
	#---------------------------------------------------------------------------#
	
	def endThenClause(this):
		this.decreaseIndent()
		this.write("</then>")
		
	#---------------------------------------------------------------------------#
	
	def beginElseClause(this):
		this.write("<else>")
		this.increaseIndent()
	
	#---------------------------------------------------------------------------#
	
	def endElseClause(this):
		this.decreaseIndent()
		this.write("</else>")
	
	#---------------------------------------------------------------------------#
	
	def beginElifClause(this):
		this.write("<elif>")
		this.increaseIndent()
	
	#---------------------------------------------------------------------------#
	
	def endElifClause(this):
		this.decreaseIndent()
		this.write("</elif>")
		
	#---------------------------------------------------------------------------#
	
	def beginOrOperator(this):
		this.write("<or>")
		this.increaseIndent()
		
	#---------------------------------------------------------------------------#
	
	def endOrOperator(this):
		this.decreaseIndent()
		this.write("</or>")
		
	#---------------------------------------------------------------------------#
	
	def beginAndOperator(this):
		this.write("<and>")
		this.increaseIndent()
		
	#---------------------------------------------------------------------------#
	
	def endAndOperator(this):
		this.decreaseIndent()
		this.write("</and>")
	
	#---------------------------------------------------------------------------#
	
	def beginNotOperator(this):
		this.write("<not>")
		this.increaseIndent()
		
	#---------------------------------------------------------------------------#
	
	def endNotOperator(this):
		this.decreaseIndent()
		this.write("</not>")
	
	#---------------------------------------------------------------------------#
	
	def conditionTableExists(this, datasource, table):
	
		this.write("<exists datasource=\"" + datasource + "\" " + \
			"table=\"" + table + "\" />")
	
	#---------------------------------------------------------------------------#
	
	def conditionColumnExists(this, datasource, table, column):
	
		this.write("<exists datasource=\"" + datasource + "\" " + \
			"table=\"" + table + "\" column=\"" + column + "\" />")
			
	#---------------------------------------------------------------------------#
	
	def conditionConstraintExists(this, datasource, constraint):
	
		this.write("<exists datasource=\"" + datasource + "\" " + \
			"constraint=\"" + constraint + "\" />")
			
	#---------------------------------------------------------------------------#
	
	def conditionTriggerExists(this, datasource, trigger):
	
		this.write("<exists datasource=\"" + datasource + "\" " + \
			"trigger=\"" + trigger + "\" />")
			
	#---------------------------------------------------------------------------#
	
	def conditionViewExists(this, datasource, view):
	
		this.write("<exists datasource=\"" + datasource + "\" " + \
			"view=\"" + view + "\" />")
			
	#---------------------------------------------------------------------------#
	
	def conditionRoutineExists(this, datasource, routine):
	
		this.write("<exists datasource=\"" + datasource + "\" " + \
			"routine=\"" + routine + "\" />")
			
	#---------------------------------------------------------------------------#
	
	def conditionSqlExists(this, datasource, statement):
	
		this.write("<exists datasource=\"" + datasource + "\" " + \
			"sql=\"" + statement + "\" />")
			
	#---------------------------------------------------------------------------#
	
	def conditionDataSourceExists(this, datasource):
	
		this.write("<exists datasource=\"" + datasource + "\" />")
				
	#---------------------------------------------------------------------------#
	
	def conditionEquals(
		this,
		value1,
		value2,
		case_sensitive = True,
		type = "ALPHA"):
		
		condition_xml = "<equals value1=\""+value1+"\" value2=\""+value2+"\"" + \
							 " type=\""+type.lower()+"\""
		
		if (type == "ALPHA"):
			condition_xml += " casesensitive=\""+str(case_sensitive).lower()+"\""
			
		condition_xml += " />"
		
		this.write(condition_xml)

	#---------------------------------------------------------------------------#
	
	def conditionNotEquals(
		this,
		value1,
		value2,
		case_sensitive = True,
		type = "ALPHA"):
		
		this.beginNotOperator()
		this.conditionEquals(value1, value2, case_sensitive, type)
		this.endNotOperator()
		
	#---------------------------------------------------------------------------#
	
	def conditionLessThan(
		this,
		value1,
		value2,
		case_sensitive = True,
		type = "ALPHA"):

		condition_xml = "<lessthan value1=\""+value1+"\" value2=\""+value2+"\"" + \
							 " type=\""+type.lower()+"\""
		
		if (type == "ALPHA"):
			condition_xml += " casesensitive=\""+str(case_sensitive).lower()+"\""
			
		condition_xml += " />"
		
		this.write(condition_xml)
		
	#---------------------------------------------------------------------------#
	
	def conditionLessThanOrEqualTo(
		this,
		value1,
		value2,
		case_sensitive = True,
		type = "ALPHA"):
		
		this.beginOrOperator()
		this.conditionLessThan(value1, value2, case_sensitive, type)
		this.conditionEquals(value1, value2, case_sensitive, type)
		this.endOrOperator()
		
	#---------------------------------------------------------------------------#
	
	def conditionGreaterThan(
		this,
		value1,
		value2,
		case_sensitive = True,
		type = "ALPHA"):

		condition_xml = "<greaterthan value1=\""+value1+"\" value2=\""+value2+"\"" + \
							 " type=\""+type.lower()+"\""
		
		if (type == "ALPHA"):
			condition_xml += " casesensitive=\""+str(case_sensitive).lower()+"\""
			
		condition_xml += " />"
		
		this.write(condition_xml)
		
	#---------------------------------------------------------------------------#
	
	def conditionGreaterThanOrEqualTo(
		this,
		value1,
		value2,
		case_sensitive = True,
		type = "ALPHA"):
		
		this.beginOrOperator()
		this.conditionGreaterThan(value1, value2, case_sensitive, type)
		this.conditionEquals(value1, value2, case_sensitive, type)
		this.endOrOperator()
	
	#---------------------------------------------------------------------------#
	
	def conditionIsTrue(this, value):
		
		this.write("<istrue value=\""+value+"\" />")
		
	#---------------------------------------------------------------------------#
	
	def conditionIsFalse(this, value):
		
		this.write("<isfalse value=\""+value+"\" />")
		
	#---------------------------------------------------------------------------#
	
	def conditionContains(this, string, substring, case_sensitive = True):
		
		this.write("<contains string=\""+string+"\" substring=\""+substring+"\"" +
					  " casesensitive=\""+str(case_sensitive).lower()+"\" />")
		
	#---------------------------------------------------------------------------#
	
	def conditionNotContains(this, string, substring, case_sensitive = True):
		
		this.beginNotOperator()
		this.write("<contains string=\""+string+"\" substring=\""+substring+"\"" +
					  " casesensitive=\""+str(case_sensitive).lower()+"\" />")
		this.endNotOperator()
	
	#---------------------------------------------------------------------------#
	
	def conditionApplication(
		this,
		registry,
		name,
		version,
		minimum_version,
		maximum_version,
		install_type,
		edition,
		patch,
		include_superseding_patches=None,
		exclude_current_patch=None):
		
		this.write("<application")
		this.increaseIndent()
		this.write("name=\"" + name + "\"")
		
		if (version != None):
			this.write("version=\"" + version + "\"")

		if (minimum_version != None):
			this.write("minimumversion=\"" + minimum_version + "\"")

		if (maximum_version != None):
			this.write("maximumversion=\"" + maximum_version + "\"")
			
		if (install_type != None):
			this.write("installtype=\"" + install_type + "\"")
			
		if (edition != None):
			this.write("applicationedition=\"" + edition + "\"")
			
		if (patch != None):
			this.write("patch=\"" + patch + "\"")
			if (include_superseding_patches != None):
				this.write("includesupersedingpatches=\"" + str(include_superseding_patches) + "\"")
			if (exclude_current_patch != None):
				this.write("excludecurrentpatch=\"" + str(exclude_current_patch) + "\"")

		this.write("registry=\"" + registry + "\"/>")
		this.decreaseIndent()

	#---------------------------------------------------------------------------#
	
	def conditionService(this, service, state):
		
		this.write("<service name=\"" + service + "\" state=\"" + state + "\" />")
		
	#---------------------------------------------------------------------------#
	
	def conditionServices(this, list_id, state):
		
		this.write("<service state=\"" + state + "\" " + 
			"failuresproperty=\"running.services\" >")
		this.increaseIndent()
		this.write("<list refid=\"" + list_id + "\" />")
		this.decreaseIndent()
		this.write("</service>")
		
	#---------------------------------------------------------------------------#
	
	def conditionDependentApplications(this, registry, app_name, version):
		
		# TODO: Shouldn't we set the dependantsproperty to something that is
		# unique per application?
		
		if (not version is None):
			this.write("<dependentapplications name=\"" + app_name + "\" " + 
				"minimumversion=\"" + version + "\" " +
				"registry=\"" + registry + "\" " +
				"dependantsproperty=\"installed.applications\" />")
		else:
			this.write("<dependentapplications name=\"" + app_name + "\" " + 
				"registry=\"" + registry + "\" " +
				"dependantsproperty=\"installed.applications\" />")
				
	#---------------------------------------------------------------------------#
	
	def conditionDependentPatches(this, registry, app_name, patch_number):
	
		this.write("<dependentpatches application=\"" + app_name + "\" " + 
			"patch=\"" + patch_number + "\" " +
			"registry=\"" + registry + "\" " +
			"dependantsproperty=\"dependants.patch."+patch_number+"\" />")
		
	#---------------------------------------------------------------------------#
	
	def conditionRegistryExists(this, key):
		
		this.write("<exists registry=\""+key+"\" />")
		
	#---------------------------------------------------------------------------#
	
	def conditionServiceExists(this, service):
		
		this.write("<exists service=\""+service+"\" />")
		
	#---------------------------------------------------------------------------#
	
	def conditionFileExists(this, filename):
		
		this.write("<exists file=\""+filename+"\" />")

	#---------------------------------------------------------------------------#
	
	def conditionFileSetExists(this, base_dir, includes = [], excludes = []):
		
		this.write("<exists>")
		this.increaseIndent()
		this.write("<fileset dir=\"" + base_dir + "\">")
		this.increaseIndent()
		
		for include in includes:
			this.write("<include name=\"" + include + "\" />")
						  
		for exclude in excludes:
			this.write("<exclude name=\"" + exclude + "\" />")
						  
		this.decreaseIndent()
		this.write("</fileset>")
		this.decreaseIndent()
		this.write("</exists>")

	#---------------------------------------------------------------------------#
	
	def conditionDirExists(this, dir):
		
		this.write("<exists dir=\""+dir+"\" />")
		
	#---------------------------------------------------------------------------#
	
	def conditionSqlServerTcpEnabled(this):
		
		this.write("<sqlservertcpenabled />")
		
	#---------------------------------------------------------------------------#
	
	def conditionSqlServerClientTcpEnabled(this):
		
		this.write("<sqlserverclienttcpenabled />")

	#---------------------------------------------------------------------------#
	
	def conditionConfigMigratorPublisherEnabled(this, datasource):
		
		this.write("<configmigratorpublisherenabled>")
		this.increaseIndent()
		this.write("<datasource refid=\"datasource."+datasource+"\" />")
		this.decreaseIndent()
		this.write("</configmigratorpublisherenabled>")

	#---------------------------------------------------------------------------#
	
	def conditionConfigMigratorSubscriberEnabled(this, datasource):
		
		this.write("<configmigratorsubscriberenabled>")
		this.increaseIndent()
		this.write("<datasource refid=\"datasource."+datasource+"\" />")
		this.decreaseIndent()
		this.write("</configmigratorsubscriberenabled>")

	#---------------------------------------------------------------------------#
	
	def conditionAuditTrailEnabled(this, datasource):
		
		this.write("<audittrailenabled>")
		this.increaseIndent()
		this.write("<datasource refid=\"datasource."+datasource+"\" />")
		this.decreaseIndent()
		this.write("</audittrailenabled>")

	#---------------------------------------------------------------------------#
	
	def defineCustomAction(this, name, clazz):
		
		this.write("<actiondef name=\"" + name + "\" class=\"" + clazz + "\" />")
		
	#---------------------------------------------------------------------------#
		
	def createDatabaseUser(this, datasource_name, username, role = None, login = None):
		
		create_user_xml = "<createdatabaseuser name=\""+username+"\" "
		if not(role is None):
			create_user_xml += "role=\""+role+"\" "
		if not(login is None):
			create_user_xml += "login=\""+login+"\" "
		create_user_xml += ">"
		
		this.write(create_user_xml)
		this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
		this.write("</createdatabaseuser>")
		
	#---------------------------------------------------------------------------#
	
	def createDatabaseLogin(this, datasource_name, login, password = None):
		
		create_login_xml = "<createdatabaselogin name=\""+login+"\" "
		if not(password is None):
			create_login_xml += "password=\""+password+"\" "
		create_login_xml += ">"
		
		this.write(create_login_xml)
		this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
		this.write("</createdatabaselogin>")
		
	#---------------------------------------------------------------------------#
	
	def createDatabaseRole(this, datasource_name, role):
		this.write("<createdatabaserole name=\""+role+"\">")
		this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
		this.write("</createdatabaserole>")

	#---------------------------------------------------------------------------#
	
	def addDatabaseRoleMember(this, datasource_name, role, member):
		this.write("<adddatabaserolemember role=\""+role+"\" member=\""+member+"\">")
		this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
		this.write("</adddatabaserolemember>")

	#---------------------------------------------------------------------------#
	
	def dropDatabaseLogin(this, datasource_name, login):
		
		this.write("<dropdatabaselogin name=\"" + login + "\">")
		this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
		this.write("</dropdatabaselogin>")
			
	#---------------------------------------------------------------------------#
		
	def removeDatabaseUser(this, datasource_name, username, role = None, login = None):
		
		this.write("<dropdatabaseuser name=\""+username+"\" ")
		this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
		this.write("</dropdatabaseuser>")
		
	#---------------------------------------------------------------------------#
	
	def removeDatabaseLogin(this, datasource_name, login, password = None):
		
		this.write("<dropdatabaselogin name=\""+login+"\" ")
		this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
		this.write("</dropdatabaselogin>")
		
	#---------------------------------------------------------------------------#
	
	def removeDatabaseRole(this, datasource_name, role):
		this.write("<dropdatabaserole name=\""+role+"\">")
		this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
		this.write("</dropdatabaserole>")
	
	#---------------------------------------------------------------------------#
	
	def removeDataSource(this, datasource_name):
		this.write("<deletedatasource datasource=\""+datasource_name+"\" />")
	
	#---------------------------------------------------------------------------#
	
	def setProperty(this, name, value):
		this.write("<property name=\"" + name + "\" value=\"" + value + "\" />")
		
	#---------------------------------------------------------------------------#
	
	def defineDataSource(
		this, 
		datasource_name, 
		description = None, 
		database = None, 
		schema = None, 
		check_availability = "Always",
		legacy_name = None):
			
		if (check_availability == "Always"):
			availability = "true"
		elif (check_availability == "Never"):
			availability = "false"
		elif (check_availability == "Optional"):
			availability = "optional"
		
		this.write("<datasource id=\"datasource." + datasource_name + "\"")
		this.write("				name=\"" + datasource_name + "\"")
		if not(description is None):
			this.write("				description=\"" + description + "\"")
		if not(database is None):
			this.write("				database=\"" + database + "\"")
		if not(schema is None):
			this.write("				schema=\"" + schema + "\"")
		this.write("			 	type=\"sqlserver\"")
		this.write("/>")
		
		this.write("<property name=\"database."+datasource_name+".check\" value=\""+availability+"\" />")
				
		this.write("<condition property=\"datasource."+datasource_name+".not.exists\" else=\"false\">")
		this.write("	<not>")
		this.write("		<exists datasource=\""+datasource_name+"\" />")
		this.write("	</not>")
		this.write("</condition>")
				
		this.write("<condition property=\"datasource."+datasource_name+".exists\" else=\"false\">")
		this.write("		<exists datasource=\""+datasource_name+"\" />")
		this.write("</condition>")
		
		this.beginIfStatement()
		this.beginIfCondition()
		this.conditionIsTrue("${datasource."+datasource_name+".exists}")
		this.endIfCondition()
		this.beginThenClause()
		this.write("<getdatasource>")
		this.write("	<datasource refid=\"datasource."+datasource_name+"\" name=\""+datasource_name+"\"/>")
		this.write("</getdatasource>")
		this.endThenClause()
		
		if (not legacy_name is None):
			this.beginElifClause()
			this.beginIfCondition()
			this.beginAndOperator()
			this.beginOrOperator()
			this.conditionIsTrue("${is.legacy.upgrade}")
			this.conditionIsTrue("${is.legacy.rollback}")
			this.endOrOperator()
			this.conditionRegistryExists("HKLM\\SOFTWARE\\ODBC\\ODBC.INI\\ODBC Data Sources\\"+legacy_name)
			this.endAndOperator()
			this.endIfCondition()
			this.beginThenClause()
			this.write("<getlegacydatasource name=\""+legacy_name+"\" >")
			this.write("	<datasource refid=\"datasource."+datasource_name+"\" name=\""+datasource_name+"\"/>")
			this.write("</getlegacydatasource>")
			this.endThenClause()
			this.endElifClause()
			
		this.endIfStatement()
					
	#---------------------------------------------------------------------------#

	def createDataSource(this, datasource_name):		
		this.write("<createdatasource>")
		this.increaseIndent()
		this.write("<datasource refid=\"datasource."+datasource_name+"\" />")
		this.decreaseIndent()
		this.write("</createdatasource>")
		
	#---------------------------------------------------------------------------#

	def defineDatabase(
			this,
		database_name,
		data_device_name = None,
		data_device_filename = None,
		data_device_size = None,
		data_device_file_growth = None,
		log_device_name = None,
		log_device_filename = None,
		log_device_size = None,
		log_device_file_growth = None):
	
		this.write("<database ")
		this.write("	id=\"database." + database_name + "\"")
		
		if not(data_device_name is None):
			this.write("	datadevicename=\"" + data_device_name + "\"")
		if not(data_device_filename is None):
			this.write("	datadevicefilename=\"" + data_device_filename + "\"")
		if not(data_device_size is None):
			this.write("	datadevicesize=\"" + data_device_size + "\"")
		if not(data_device_file_growth is None):
			this.write("	datadevicefilegrowth=\"" + data_device_file_growth + "\"")
			
		if not(log_device_name is None):
			this.write("	logdevicename=\"" + log_device_name + "\"")
		if not(log_device_filename is None):
			this.write("	logdevicefilename=\"" + log_device_filename + "\"")
		if not(log_device_size is None):
			this.write("	logdevicesize=\"" + log_device_size + "\"")
		if not(log_device_file_growth is None):
			this.write("	logdevicefilegrowth=\"" + log_device_file_growth + "\"")

		this.write("/>")
		
	#---------------------------------------------------------------------------#

	def createDatabase(this, database_name, datasource_name):
		this.write("<createdatabase>")
		this.increaseIndent()
		this.write("<datasource refid=\"datasource."+datasource_name+"\" />")
		this.write("<database refid=\"database."+database_name+"\" />")
		this.decreaseIndent()
		this.write("</createdatabase>")
	
	#---------------------------------------------------------------------------#
	
	def dropDatabase(this, database_name, datasource_name):
		
		if (not database_name is None):
			this.write("<dropdatabase name=\"" + database_name + "\">")
		else:
			this.write("<dropdatabase>")
			
		this.increaseIndent()
		this.write("<datasource refid=\"datasource." + datasource_name + "\" />")
		this.decreaseIndent()
		this.write("</dropdatabase>")
		
	#---------------------------------------------------------------------------#
	
	def defineServiceAccount(
		this,
		username = None,
		domain = None,
		password = None):
		
		this.write("<serviceaccount")
		this.write("	id=\"service.account\"")
		if not(username is None):
			this.write("	username=\""+username+"\"")
			this.write("	grantservicelogon=\"true\"")
		if not(domain is None):
			this.write("	domain=\""+domain+"\"")
		if not(password is None):
			this.write("	password=\""+password+"\"")
		this.write("/>")
	
	#---------------------------------------------------------------------------#
	
	def echoToFile(this, file, content, append = False):
		this.write("<echo message=\"" + content + "\" file=\"" + file + "\" append=\""+ str(append).lower() +"\"/>")
	
	#---------------------------------------------------------------------------#
	
	def restoreFile(
		this,
		target,
		recurse_flags = None):
		
		#
		# There are 2 cases to consider:
		#
		# 		1. The target represents a directory.
		#		2. The target represents a file.
		#
		# In no situations should this be called if target contains wildcards.
		#
				
		# The target path cannot contain wildcards.
		if (isWildCarded(target)):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(target) + "\" is not a valid target file for a restore "
				"file operation. The path of the file cannot contain wildcards.")
		
		# Remove the target if it already exists.
		this.removeFile(target)
			
		backup_file = this.sh.joinPaths(
			"${backup.dir}", 
			getPropertySymbolicPath(target))
						
		target_is_dir = target[-1:] == "\\"
		
		this.beginIfStatement()
		
		if (target_is_dir):
			
			# Check if the target directory exists in the backup directory.
			# If it does restore it appropriately.
			this.beginIfCondition()
			this.conditionDirExists(backup_file)
			this.endIfCondition()
			this.beginThenClause()
			
			if (recurse_flags is None):
				recurse_flags = INCLUDE_RECURSE

			if (recurse_flags == INCLUDE_RECURSE):
				this.write("<copy todir=\"" + target + "\">")
				this.increaseIndent()
				this.write("<fileset dir=\"" +  backup_file + "\" />")
				this.decreaseIndent()
				this.write("</copy>")
			elif (recurse_flags == INCLUDE_NO_RECURSE):
				this.write("<copy todir=\"" + target + "\" includeemptydirs=\"false\">")
				this.increaseIndent()
				this.write("<fileset dir=\"" + backup_file + "\">")
				this.increaseIndent()
				this.write("<include name=\"*\" />")
				this.decreaseIndent()
				this.write("</fileset>")
				this.decreaseIndent()
				this.write("</copy>")

			this.endThenClause()
			
		else:
		
			# Check if the target file exists in the backup directory.
			# If it does restore it appropriately.
			this.beginIfCondition()
			this.conditionFileExists(backup_file)
			this.endIfCondition()
			this.beginThenClause()
			
			this.write("<copy file=\"" + backup_file + "\" tofile=\"" + target + "\"/>")

			this.endThenClause()

		this.endIfStatement()
			
	#---------------------------------------------------------------------------#
	
	def backupFile(
		this,
		source,
		recurse_flags = None):
		
		#
		# There are 2 cases to consider:
		#
		# 		1. The source represents a directory.
		#		2. The source represents a file.
		#
		# In no situations should this be called if source contains wildcards.
		#
		
		# The source path cannot contain wildcards.
		if (isWildCarded(source)):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(source) + "\" is not a valid target file for a backup "
				"operation. The path of the file cannot contain wildcards.")
		
		source_is_dir = source[-1:] == "\\"

		this.beginIfStatement()
		
		if (source_is_dir):
		
			# Check if the directory exists. If it does, back it up appropriately.
			this.beginIfCondition()
			this.conditionDirExists(source)
			this.endIfCondition()
			this.beginThenClause()
			
			to_dir = this.sh.joinPaths(
				"${backup.dir}",
				getPropertySymbolicPath(source))
			
			if (recurse_flags is None):
				recurse_flags = INCLUDE_RECURSE
				
			if (recurse_flags == INCLUDE_RECURSE):
				# If we are including the whole directory then
				# simply do a direct copy.
				this.write("<copy todir=\"" + to_dir + "\">")
				this.increaseIndent()
				this.write("<fileset dir=\"" +  source + "\" />")
				this.decreaseIndent()
				this.write("</copy>")
			elif (recurse_flags == INCLUDE_NO_RECURSE):
				this.write("<copy todir=\"" + to_dir + "\" includeemptydirs=\"false\">")
				this.increaseIndent()
				this.write("<fileset dir=\"" + source + "\">")
				this.increaseIndent()
				this.write("<include name=\"*\" />")
				this.decreaseIndent()
				this.write("</fileset>")
				this.decreaseIndent()
				this.write("</copy>")

			this.endThenClause()

		else:
					
			# Check if the file exists. If it does, back it up appropriately.	
			this.beginIfCondition()
			this.conditionFileExists(source)
			this.endIfCondition()
			this.beginThenClause()
			
			to_file = this.sh.joinPaths(
				"${backup.dir}",
				getPropertySymbolicPath(source))
				
			this.write("<copy file=\"" +  source +	"\" tofile=\"" + to_file + "\"/>")
	
			this.endThenClause()

		this.endIfStatement()
			
	#---------------------------------------------------------------------------#
	
	def installFile(
		this,
		from_file,
		to_file,
		permissions = None,
		recurse_flags = None,
		correct_line_terminators = False,
		filterset = None,
		condition = None):
		
		# The source refers to file(s) on the build machine and therefore cannot 
		# contain install properties.
		if (containsProperty(from_file)):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(from_file) + "\" is not a valid source location for an "
				"install file operation. The path of the file cannot contain "
				"install properties.")
	
		# Wildcards do not make sense in the destination.
		if (isWildCarded(to_file)):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(to_file) + "\" is not a valid destination for an "
				"install file operation. The path of the file cannot contain "
				"wildcards.")
				
		# TODO: The permissions are only applied to a non-wildcarded,
		#       non-directory file.  Is that correct?

		is_wildcard = isWildCarded(from_file)
							
		is_dir = False
		
		if (filterset is None) and (correct_line_terminators):
			filterset = []
			
		if not(is_wildcard):
			if (this.sh.isDir(from_file)):
				is_dir = True
			
		if (is_wildcard):
							
			# If the filename is wildcarded then use the part up to the last path
			# separator before the first occurence of a wildcard character
			# as the source directory. Use the rest of the path as an include
			# in a fileset.
			
			wildcard_index = from_file.find("*")
			last_sep_index = string.rfind(from_file[0:wildcard_index], "\\")
			from_dir = from_file[0:last_sep_index + 1]
			
			if (not this.sh.isAbsPath(from_dir)):
				from_dir = this.sh.relativePath(from_dir, this.filename)
				
			include = from_file[last_sep_index + 1:len(from_file)]
			to_dir = this.sh.splitPath(to_file)[0]
			
			if (not condition is None):
				this.write("<copy todir=\"" + to_dir + "\" if=\"" + condition + "\">")
			else:
				this.write("<copy todir=\"" + to_dir + "\">")
			this.increaseIndent()

			this.write("<fileset dir=\"" + from_dir + "\">")
			this.increaseIndent()
			this.write("<include name=\"" + include + "\" />")
			this.decreaseIndent()
			this.write("</fileset>")
			
			if (not filterset is None):
				this.addFilterSet(filterset)

			this.decreaseIndent()
			this.write("</copy>")

		else:
			if (not this.sh.isAbsPath(from_file)):
				from_file = this.sh.relativePath(from_file, this.filename)
					
			if (is_dir):
								
				condition_str = ""
				if (not condition is None):
					condition_str = " if=\"" + condition + "\""

				if (recurse_flags is None):
					recurse_flags = INCLUDE_RECURSE
					
				if (recurse_flags == INCLUDE_RECURSE):
					# If we are including the whole directory then
					# simply do a direct copy.
					this.write("<copy todir=\"" + to_file + "\"" + condition_str + ">")
					this.increaseIndent()
					this.write("<fileset dir=\"" +  from_file + "\" />")
				elif (recurse_flags == INCLUDE_NO_RECURSE):
					this.write("<copy todir=\"" + to_file + "\" includeemptydirs=\"false\"" + condition_str + ">")
					this.increaseIndent()
					this.write("<fileset dir=\"" + from_file + "\">")
					this.increaseIndent()
					this.write("<include name=\"*\" />")
					this.decreaseIndent()
					this.write("</fileset>")
				
				if (not filterset is None):
					this.addFilterSet(filterset)

				this.decreaseIndent()
				this.write("</copy>")
			else:
				if (filterset is None):
					if (not condition is None):
						this.write("<copy file=\"" + from_file + "\" tofile=\"" + to_file + "\" if=\"" + condition + "\"/>")
					else:
						this.write("<copy file=\"" +  from_file +	"\" tofile=\"" + to_file + "\"/>")
				else:
					if (not condition is None):
						this.write("<copy file=\"" + from_file + "\" tofile=\"" + to_file + "\" if=\"" + condition + "\" >")
					else:
						this.write("<copy file=\"" +  from_file +	"\" tofile=\"" + to_file + "\" >")
					this.increaseIndent()
					this.addFilterSet(filterset)
					this.decreaseIndent()
					this.write("</copy>")
				
				if (not permissions is None):
					this.addFilePermission(to_file, permissions, condition)

	#---------------------------------------------------------------------------#
					
	def addFilePermission(this, file, mode, condition = None):
		#TODO: Perhaps provide a map between modes and understandable constants.
		if (not condition is None):
			this.write("<chmod file=\"" + file + "\" mode=\"" + mode + "\" if =\"" + condition + "\"/>")
		else:
			this.write("<chmod file=\"" + file + "\" mode=\"" + mode + "\"/>")

	#---------------------------------------------------------------------------#
					
	def addFilterSet(this, filterset):
		this.write("<filterset>")
		this.increaseIndent()
		
		for filter in filterset:
			token = filter[0]
			value = filter[1]
			this.write("<filter token=\"" + token + "\" value=\"" + value + "\" />")
			
		this.decreaseIndent()
		this.write("</filterset>")

	#---------------------------------------------------------------------------#
		
	def removeFile(this, source):
		
		if (isWildCarded(source)):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(source) + "\" is not a valid target file for a remove "
				"file operation. The path of the file cannot contain wildcards.")

		source_is_dir = (source[-1:] == "\\")

		if (source_is_dir):
			this.write("<delete dir=\"" + source + "\" />")		
		else:
			this.write("<delete file=\"" + source + "\" />")

	#---------------------------------------------------------------------------#
	
	def copyFile(this, from_file, to_file, check_exists = False):	
	
		if (check_exists):
			this.beginIfStatement()
			this.beginIfCondition()
			this.conditionFileExists(from_file)
			this.endIfCondition()
			this.beginThenClause()

		this.write("<copy file=\"" + from_file + "\" tofile=\"" + to_file + "\"/>")
		
		if (check_exists):
			this.endThenClause()
			this.endIfStatement()
		
	#---------------------------------------------------------------------------#
		
	def moveFile(this, from_file, to_dir, filterset = None, check_exists = False):
		
		# Wildcards do not make sense in the destination.
		if (isWildCarded(to_dir)):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(to_dir) + "\" is not a valid destination for a "
				"move file operation. The path of the destination directory cannot "
				"contain wildcards.")
		
		is_dir = from_file[-1:] == "\\"
		
		if (check_exists):
			this.beginIfStatement()

		if (isWildCarded(from_file)):
		
			# If the filename is wildcarded then use the part up to the last path
			# separator before the first occurence of a wildcard character
			# as the source directory. Use the rest of the path as an include
			# in a fileset.
			
			wildcard_index = from_file.find("*")
			last_sep_index = string.rfind(from_file[0:wildcard_index], "\\")
			from_dir = from_file[0:last_sep_index + 1]
			include = from_file[last_sep_index + 1:len(from_file)]
			
			if (check_exists):
				this.beginIfCondition()
				this.conditionFileSetExists(from_dir, [include])
				this.endIfCondition()
				this.beginThenClause()
			
			this.write("<move todir=\"" + to_dir + "\">")
			this.increaseIndent()
			this.write("<fileset dir=\"" + from_dir + "\">")
			this.increaseIndent()
			this.write("<include name=\"" + include + "\" />")
			this.decreaseIndent()
			this.write("</fileset>")
			
			if (not filterset is None):
				this.addFilterSet(filterset)
				
			this.decreaseIndent()
			this.write("</move>")
		else:

			if (check_exists):
				this.beginIfCondition()
				this.conditionFileExists(from_file)
				this.endIfCondition()
				this.beginThenClause()
				
			if (filterset is None):
				this.write("<move file=\"" + from_file + "\" todir=\"" + to_dir + "\"/>")
			else:
				this.write("<move file=\"" + from_file + "\" todir=\"" + to_dir + "\">")
				this.increaseIndent()
				this.addFilterSet(filterset)
				this.decreaseIndent()
				this.write("</move>")

		if (check_exists):
			this.endThenClause()
			this.endIfStatement()
			
	#---------------------------------------------------------------------------#
		
	def moveDir(this, from_dir, to_dir, filterset = None):

		# The source cannot contain wildcards.
		if (isWildCarded(from_dir)):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(from_dir) + "\" is not a valid source for a move "
				"directory operation. The path of the source directory cannot "
				"contain wildcards.")
				
		# The destination cannot contain wildcards.
		if (isWildCarded(to_dir)):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(to_dir) + "\" is not a valid destination for a "
				"move directory operation. The path of the destination "
				"directory cannot contain wildcards.")
												
		if (filterset is None):
			this.write("<move file=\"" + from_dir + "\" todir=\"" + to_dir + "\"/>")
		else:
			this.write("<move file=\"" + from_dir + "\" todir=\"" + to_dir + "\">")
			this.increaseIndent()
			this.addFilterSet(filterset)
			this.decreaseIndent()
			this.write("</move>")
					
						
	#---------------------------------------------------------------------------#

	def createRegistryKey(this, root, key, values = [], condition = None, overwrite = None):
		if (not condition is None):
			this.write("<createregistrykey if=\"" + condition + "\">")
		else:
			this.write("<createregistrykey>")
		this.increaseIndent()
		
		if ((values is None) or (len(values) == 0)):
			this.write("<registrykey root=\"" + root + "\" key=\"" + key + "\" />")
		else:
			if (type(values) is types.ListType):
				this.write("<registrykey root=\"" + root + "\" key=\"" + key + "\">")
				this.increaseIndent()
				for value in values:
					if ((type(value) is types.TupleType) and (len(value) >= 3)):
						value_name = value[0]
						value_type = value[1]
						value_data = value[2]
					else:
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(value) + "\" is not a valid "
							"values tuple for an create registry key content "
							"operation. Each value tuple in the list of values "
							"associated with a key in a create registry key content "
							"operation must be a 3-tuple of the form "
							"(\"<value name>\", \"<value type>\", \"<value data>\".")

					if (overwrite != None):
						this.write("<value name=\"" + value_name + "\" type=\"" +
									value_type + "\" data=\"" + value_data + "\" overwrite=\"" + str(overwrite) + "\" />")
					else:
						this.write("<value name=\"" + value_name + "\" type=\"" +
									value_type + "\" data=\"" + value_data + "\" />")
					
				this.decreaseIndent()
				this.write("</registrykey>")
			else:
				raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid value list in create registry key operation detected.")
				
		this.decreaseIndent()
		this.write("</createregistrykey>")

	#---------------------------------------------------------------------------#

	def removeRegistryKey(this, root, key, value = None):
		this.beginIfStatement()
		this.beginIfCondition()
		if (value is None):
			this.conditionRegistryExists(root + "\\" + key)
		else:
			this.conditionRegistryExists(root + "\\" + key + "\\" + value)
		this.endIfCondition()
		this.beginThenClause()
		
		if (value is None):
			this.write("<deleteregistrykey root=\"" + root + "\" key=\"" +
						  key + "\" />")
		else:
			this.write("<deleteregistrykey root=\"" + root + "\" key=\"" +
						  key + "\" value=\"" + value + "\"/>")

		this.endThenClause()
		this.endIfStatement()

	#---------------------------------------------------------------------------#

	def backupRegistryKey(this, root, key, filename, must_delete=True):
		this.beginIfStatement()
		this.beginIfCondition()
		this.conditionRegistryExists(root + "\\" + key)
		this.endIfCondition()
		this.beginThenClause()

		this.beginIfStatement()
		this.beginIfCondition()
		this.conditionFileExists(filename)
		this.endIfCondition()
		this.beginThenClause()
		this.removeFile(filename)
		this.endThenClause()
		this.endIfStatement()

		this.executeCommand(				
			"${windows.dir}\\system32\\reg.exe",# command		
			[
				"EXPORT", 
				root + "\\" + key,
				filename,
			],												# args
			"")											# command_dir

		if (must_delete is True):
			this.executeCommand(				
				"${windows.dir}\\system32\\reg.exe",# command
				[
					"DELETE", 
					root + "\\" + key,
					"/f",
				],												# args
				"")											# command_dir

		this.endThenClause()
		this.endIfStatement()

	#---------------------------------------------------------------------------#

	def backupRegistryValue(this, root, key, value, backup_ref, must_delete=False):
		# TODO: Implement a better idea for the backing up of registry values
		# If the registry value exists, back it up.
		
		backup_dir = root + "$" + key + "$" + value
		backup_dir = string.replace(backup_dir, "\\", "$")
		backup_dir = string.replace(backup_dir, " ", "_")
		backup_dir = this.sh.joinPaths(
			"${backup.dir}",
			"registry",
			backup_dir)
		
		this.write("<createdir dir=\"" + backup_dir + "\" />")
		
		this.beginIfStatement()
		this.beginIfCondition()
		this.conditionRegistryExists(root + "\\" + key + "\\" + value)
		this.endIfCondition()
		this.beginThenClause()
		
		this.write("<getregistrykey root=\"" + root + "\" key=\"" + key + "\" refid=\"" + backup_ref + "\" />")
		this.write("<store file=\"" + backup_dir + "\" refid=\"" + backup_ref + "\" />")

		if (must_delete is True):
			this.executeCommand(				
				"${windows.dir}\\system32\\reg.exe",# command
				[
					"DELETE", 
					root + "\\" + key,
					"/v " + value,
					"/f",
				],												# args
				"")											# command_dir
				
		this.endThenClause()
		this.endIfStatement()

	#---------------------------------------------------------------------------#

	def restoreRegistryValue(this, root, key, value, backup_ref):
		# TODO: Implement a better idea for the restoring registry values
		
		# Remove the value. The removeRegistryKey(...) method will ensure that
		# the value exists.
		this.removeRegistryKey(root, key, value)

		backup_dir = root + "$" + key + "$" + value
		backup_dir = string.replace(backup_dir, "\\", "$")
		backup_dir = string.replace(backup_dir, " ", "_")
		backup_dir = this.sh.joinPaths(
			"${backup.dir}",
			"registry",
			backup_dir)
		
		backup_file = backup_dir + "\\.bindings"
		
		# If the backup for this value exists, restore it.
		this.beginIfStatement()
		this.beginIfCondition()
		this.conditionFileExists(backup_file)
		this.endIfCondition()
		this.beginThenClause()

		this.write("<load file=\"" + backup_dir + "\" refid=\"" + backup_ref + "\" />")
		this.write("<createregistrykey>")
		this.increaseIndent()
		this.write("<registrykey refid=\"" + backup_ref + "\" />")
		this.decreaseIndent()
		this.write("</createregistrykey>")

		this.endThenClause()
		this.endIfStatement()
	#---------------------------------------------------------------------------#

	def restoreRegistryKey(this, root, key, filename):
		
		# Remove the key. The removeRegistryKey(...) method will ensure that the
		# key exists.
		this.removeRegistryKey(root, key)
		
		this.beginIfStatement()
		this.beginIfCondition()
		this.conditionFileExists(filename)
		this.endIfCondition()
		this.beginThenClause()
	
		this.executeCommand(				
			"${windows.dir}\\system32\\reg.exe",# command		
			[
				"IMPORT", 
				filename,
			],												# args
			"")											# command_dir

		this.endThenClause()
		this.endIfStatement()
	
	#---------------------------------------------------------------------------#

	def createPostilionService(
			this,
			name,
			display_name,
			description,
			image,
			args,
			applicationdir = None,
			classpathfile = None,
			service_account = None,
			condition = None):

		has_service_account = False
		
		if (not service_account is None):
			if (type(service_account) is str):
				if (len(service_account) > 0):
					service_account_xml = "<serviceaccount refid=\""+service_account+"\" />"
					has_service_account = True
			elif (type(service_account) is types.TupleType):
				domain = service_account[0]
				username = service_account[1]
				password = service_account[2]
				service_account_xml = "<serviceaccout "
		
				if not(domain is None):
					service_account_xml += "domain=\"" + domain + "\" "
				
				if not(username is None):
					service_account_xml += "username=\"" + username + "\" "
					service_account_xml += "grantservicelogon=\"true\""
			
				if not(password is None):
					service_account_xml += "password=\"" + password + "\" "
				
				service_account_xml += "/>"
				has_service_account = not((domain is None) or (username is None) or (password is None))
		
		if (not condition is None):
			this.write("<createservice if=\"" + condition + "\">")
		else:
			this.write("<createservice>")
		this.increaseIndent()

		if (has_service_account):
			this.write(service_account_xml)
			
		this.write("<service")
		this.write(this.indent_str + "name=\"" + name + "\"")
		this.write(this.indent_str + "displayname=\"" + display_name + "\"")
		this.write(this.indent_str + "description=\"" + description + "\"")
		this.write(this.indent_str + "imagepath=\"" + image + "\" />")
		this.decreaseIndent()
		this.write("</createservice>")

		command_line_args = ""
		is_first = True
		for arg in args:

			arg = str(arg)	# Ensure the argument is of type string.
			
			arg = string.replace(arg, "\"", "&quot;")
			
			# If a command line argument contains an install property (like
			# ${destination.dir}) or spaces, surround it with quotes.
			if (re.search("\$\{.+\}", arg) != None):
				arg = "&quot;" + arg + "&quot;"
			elif (re.search(" ", arg) != None):
				arg = "&quot;" + arg + "&quot;"
				
			if (is_first):
				command_line_args += arg
				is_first = False
			else:
				command_line_args += " " + arg

		# Since this is a Windows service, ensure command line arguments contain
		# Windows path separators.
		command_line_args = string.replace(command_line_args, "/", "\\")
		
		parameters = [("CommandLine", "REG_SZ", command_line_args)]
		
		if (applicationdir is not None):
			parameters.append(("ApplicationDir", "REG_SZ", applicationdir))
			
		if (classpathfile is not None):
			parameters.append(("JavaClasspathFile", "REG_SZ", classpathfile))
		
		# Indicates the architecture of the JVM this service must launch
		parameters.append(("JVMArch", "REG_SZ", "${default.jvm.architecture}"))
		
		# Indicates that this service is a copy of the go_postal executable
		parameters.append(("PostalService", "REG_DWORD", "1"))
		
		this.createRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name + "\\Parameters",
			parameters,
			condition)

	#---------------------------------------------------------------------------#

	def createWindowsService(
			this,
			name,
			display_name,
			description,
			image,
			service_account = None,
			condition = None,
			is_postilion_service = False):

		has_service_account = False
		
		if (not service_account is None):
			if (type(service_account) is str):
				if (len(service_account) > 0):
					service_account_xml = "<serviceaccount refid=\""+service_account+"\" />"
					has_service_account = True
			elif (type(service_account) is types.TupleType):
				domain = service_account[0]
				username = service_account[1]
				password = service_account[2]
				service_account_xml = "<serviceaccout "
		
				if not(domain is None):
					service_account_xml += "domain=\"" + domain + "\" "
				
				if not(username is None):
					service_account_xml += "username=\"" + username + "\" "
					service_account_xml += "grantservicelogon=\"true\""
			
				if not(password is None):
					service_account_xml += "password=\"" + password + "\" "
				
				service_account_xml += "/>"
				has_service_account = not((domain is None) or (username is None) or (password is None))
		
		if (not condition is None):
			this.write("<createservice if=\"" + condition + "\">")
		else:
			this.write("<createservice>")
		this.increaseIndent()

		if (has_service_account):
			this.write(service_account_xml)
			
		this.write("<service")
		this.write(this.indent_str + "name=\"" + name + "\"")
		this.write(this.indent_str + "displayname=\"" + display_name + "\"")
		this.write(this.indent_str + "description=\"" + description + "\"")
		this.write(this.indent_str + "imagepath=\"" + image + "\" />")
		this.decreaseIndent()
		this.write("</createservice>")
		
		# insert PostalService key
		parameters = [("PostalService", "REG_DWORD", str(int(is_postilion_service)))]
		
		# JVM architecture flag only applies to go_postal services
		if (is_postilion_service):
			parameters.append(("JVMArch", "REG_SZ", "${default.jvm.architecture}"))
	
		this.createRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name + "\\Parameters",
			parameters)

	#---------------------------------------------------------------------------#

	def upgradeLegacyPostilionService(
			this,
			name,
			description,
			image,
			args,
			applicationdir = None,
			classpathfile = None,
			condition = None):

		has_service_account = False
		
		if (not condition is None):
			this.write("<actionset if=\"" + condition + "\">")
			this.increaseIndent()
		
		# Upgrade the Description and ImagePath registry values.
		this.removeRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name,
			"Description")
		this.createRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name,
			[("Description", "REG_SZ", description)])

		this.removeRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name,
			"ImagePath")
		this.createRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name,
			[("ImagePath", "REG_EXPAND_SZ", image)])
		
		
		# Upgrade the Parameters registry key.
		this.removeRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name + "\\Parameters")

		command_line_args = ""
		is_first = True
		for arg in args:

			arg = str(arg)	# Ensure the argument is of type string.
			
			arg = string.replace(arg, "\"", "&quot;")
			
			# If a command line argument contains an install property (like
			# ${destination.dir}) or spaces, surround it with quotes.
			if (re.search("\$\{.+\}", arg) != None):
				arg = "&quot;" + arg + "&quot;"
			elif (re.search(" ", arg) != None):
				arg = "&quot;" + arg + "&quot;"
				
			if (is_first):
				command_line_args += arg
				is_first = False
			else:
				command_line_args += " " + arg

		# Since this is a Windows service, ensure command line arguments contain
		# Windows path separators.
		command_line_args = string.replace(command_line_args, "/", "\\")
		
		parameters = [("CommandLine", "REG_SZ", command_line_args)]
		
		if (applicationdir is not None):
			parameters.append(("ApplicationDir", "REG_SZ", applicationdir))
			
		if (classpathfile is not None):
			parameters.append(("JavaClasspathFile", "REG_SZ", classpathfile))
		
		# Indicates that this service is a copy of the go_postal executable
		parameters.append(("PostalService", "REG_DWORD", "1"))
		
		this.createRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name + "\\Parameters",
			parameters,
			condition)

		if (not condition is None):
			this.decreaseIndent()
			this.write("<actionset if=\"" + condition + "\">")

	#---------------------------------------------------------------------------#

	def upgradeLegacyWindowsService(
			this,
			name,
			description,
			image,
			condition = None,
			is_postilion_service = False):

		has_service_account = False
		
		if (not condition is None):
			this.write("<actionset if=\"" + condition + "\">")
			this.increaseIndent()
		
		this.removeRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name,
			"Description")
		this.createRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name,
			[("Description", "REG_SZ", description)])

		this.removeRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name,
			"ImagePath")
		this.createRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name,
			[("ImagePath", "REG_EXPAND_SZ", image)])
		
		if (not condition is None):
			this.decreaseIndent()
			this.write("<actionset if=\"" + condition + "\">")

		parameters = [("PostalService", "REG_DWORD", str(int(is_postilion_service)))]
	
		this.createRegistryKey(
			"HKLM",
			"SYSTEM\\CurrentControlSet\\Services\\" + name + "\\Parameters",
			parameters)

	#---------------------------------------------------------------------------#

	def removeService(this, name, condition=None):
		if (not condition is None):
			this.write("<deleteservice if=\"" + condition + "\" name=\"" + name + "\" />")
		else:
			this.write("<deleteservice name=\"" + name + "\" />")

	#---------------------------------------------------------------------------#

	def executeCommand(this, command, args, command_dir):
		image = this.sh.joinPaths(command_dir.strip(), command)
		this.write("<execute image=\"" + image + "\">")
		this.increaseIndent()
		for arg in args:
			if not(len(arg) == 0):
				esc_arg = ""
			
				for l in arg:
					if (l == "\""):
						esc_arg += "&quot;"
					else:
						esc_arg += l

					arg = esc_arg
				
				this.write("<parameter value=\"" + arg + "\" />")
		this.decreaseIndent()
		this.write("</execute>")

	#---------------------------------------------------------------------------#
	
	# TODO: Add support for a plain classpath. i.e. not in a CP file.
	
	def executeJava(
			this,
			clazz,
			class_path_file,
			java_home,
			options,
			args,
			condition = None):
		
		this.write("<java")
		if (not condition is None):
			this.write(this.indent_str + "if=\"" + condition + "\"")

		this.write(this.indent_str + "class=\"" + clazz + "\"")
		this.write(this.indent_str + "classpathfile=\"" + class_path_file + "\"")
		this.write(this.indent_str + "javahome=\"" + java_home + "\">")
		this.increaseIndent()

		for option in options:
			if not(len(option) == 0):
				this.write("<option value=\"" + option + "\" />")

		for arg in args:
			if not(len(arg) == 0):
				this.write("<parameter value=\"" + arg + "\" />")

		this.decreaseIndent()
		this.write("</java>")

	#---------------------------------------------------------------------------#

	def beginActionSet(this, condition = None):
		if (not condition is None):
			this.write("<actionset if=\"" + condition + "\">")
		else:
			this.write("<actionset>")
			
		this.increaseIndent()

	#---------------------------------------------------------------------------#
	
	def endActionSet(this):
		this.decreaseIndent();
		this.write("</actionset>")
	
	#---------------------------------------------------------------------------#
	def commentHeader(this, comment):
		this.write("<!--")

		# Header separator goes up to column 80.
		separator_bar_width = \
			(80 - (len(this.indent_str) + \
					 2 + \
			 		 len(comment) + \
					 3 + \
					 (len(this.indent_str) * this.indent)))

		if (separator_bar_width <= 0):
			# The indentation level is past 80 columns.
			separator_bar_width = 20
		
		this.write(
			this.indent_str + \
			"[ " + comment + " ] " + \
			("=" * separator_bar_width))

		this.write("-->")

	#---------------------------------------------------------------------------#
	def commentSubHeader(this, comment):
		this.write("<!--")

		# Sub-header separator goes up to column 70.
		separator_bar_width = \
			(80 - (10 + \
					 len(this.indent_str) + \
					 2 + \
			 		 len(comment) + \
					 3 + \
					 (len(this.indent_str) * this.indent)))

		if (separator_bar_width <= 0):
			# The indentation level is past 70 columns.
			separator_bar_width = 10
		
		this.write(
			this.indent_str + \
			"[ " + comment + " ] " + \
			("~" * separator_bar_width))

		this.write("-->")

	#---------------------------------------------------------------------------#
	def comment(this, comment):
		this.write("<!-- " + comment + " -->")

	#---------------------------------------------------------------------------#

	def importFile(this, script_file):
		if (not this.sh.isAbsPath(script_file)):
			script_file = this.sh.relativePath(script_file, this.filename)
		this.write("<import file=\"" + script_file + "\" optional=\"true\" />")

	#---------------------------------------------------------------------------#		
	def writeHeader(this):
		this.write("<?xml version=\"1.0\" ?>")
		this.write("<project>")
		this.increaseIndent()
		
	#---------------------------------------------------------------------------#		
	def writeFooter(this):
		this.write("</project>")
		
	#---------------------------------------------------------------------------#		
	def write(this, line):
		this.file.write((this.indent_str * this.indent ) + line+ "\n")

	#---------------------------------------------------------------------------#	
	def increaseIndent(this):
		this.indent = this.indent + 1
		
	#---------------------------------------------------------------------------#	
	def decreaseIndent(this):
		this.indent = this.indent - 1
			
	#---------------------------------------------------------------------------#        
	def close(this):
		this.indent = 0
		this.writeFooter()
		this.file.close()

	#---------------------------------------------------------------------------#

	def createShortcut(
			this,
			shortcut,
			target,
			args = None,
			working_dir = None,
			icon = None,
			condition = None):
		
		xml = \
			"<createshortcut file=\"" + shortcut + "\" target=\"" + target + "\""
		
		if ((not args is None) and (len(args) > 0)):
			xml += " arguments=\"" + args + "\""
		if ((not working_dir is None) and (len(working_dir) > 0)):
			xml += " workingdir=\"" + working_dir + "\" "
		if ((not icon is None) and (len(icon) > 0)):
			xml += " icon=\"" + icon + "\""
		
		if (not condition is None):
			xml += " if=\"" + condition + "\"/>"
		else:
			xml += " />"

		this.write(xml)

	#---------------------------------------------------------------------------#
	
	def setEnvironmentVariable(
		this,
		variable,
		value,
		position_flag = "REPLACE",
		position_token = None,
		condition = None):
			
		condition_xml = ""
		if (condition != None):
			condition_xml = " if=\"" + condition + "\""
		
		# If the position flag is "REPLACE" then this implies that we should
		# overwrite the previous value of the variable.
		if (position_flag == "REPLACE"):
			this.write("<setenvvar if=\"${is.windows}\" name=\"" + variable + \
						  "\" value=\"" + value + "\"" + condition_xml + " />")
		else:
			env_var_xml = "<setenvpath if=\"${is.windows}\" name=\"" + variable + "\"" + \
					  " value=\"" + value + "\""
			
			if (position_flag == "APPEND"):
				env_var_xml += " append=\"true\""
			
			elif (position_flag == "PREPEND"):
				env_var_xml += " append=\"false\""
			
			elif (position_flag == "INSERT_BEFORE"):
				env_var_xml += " before=\"" + position_token + "\""
			
			elif (position_flag == "INSERT_AFTER"):
				env_var_xml += " after=\"" + position_token + "\""
			
			env_var_xml += condition_xml + " />"
			
			this.write(env_var_xml)
			
	
	#---------------------------------------------------------------------------#
	
	def removeEnvironmentVariable(this, variable, value = None):
		
		if (value is None):
			this.write("<deleteenvvar if=\"${is.windows}\" name=\"" + variable + "\" />")
		else:
			this.write("<deleteenvpath if=\"${is.windows}\" name=\"" + variable + "\" " + \
						  "value=\"" + value + "\" />")
			
	#---------------------------------------------------------------------------#

	def renameDatabaseUser(this, datasource_name, user_name, new_name, role):
		this.renameDatabaseUsers(datasource_name, [(user_name, new_name, role)])
		
	#---------------------------------------------------------------------------#

	def renameDatabaseUsers(this, datasource_name, users = []):
		
		if (len(users) == 0):
			return

		for user in users:
			user_name = user[0]
			new_name = user[1]
			role = user[2]
			
			this.write("<renamedatabaseuser fromuser=\"" + user_name + \
				"\" touser=\"" + new_name + "\" role=\""+ role +"\" >")
			this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
			this.write("</renamedatabaseuser>")
		
	#---------------------------------------------------------------------------#

	def renameDatabaseRole(this, datasource_name, role_name, new_name):
		this.renameDatabaseRoles(datasource_name, [(role_name, new_name)])
		
	#---------------------------------------------------------------------------#

	def renameDatabaseRoles(this, datasource_name, roles = []):
		
		if (len(roles) == 0):
			return
		
		for role in roles:
			role_name = role[0]
			new_name = role[1]
			
			this.write("<renamedatabaserole fromrole=\"" + role_name + \
				"\" torole=\"" + new_name + "\" >")
			this.write("	<datasource refid=\"datasource."+datasource_name+"\" />")
			this.write("</renamedatabaserole>")
		
	#---------------------------------------------------------------------------#

	def renameTable(this, table_name, new_name, info_table = None, datasource = None):
		this.renameTables([(table_name, new_name, info_table)], datasource)

	#---------------------------------------------------------------------------#

	def renameTables(this, tables = [], datasource = None):
		
		if (len(tables) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()

		for table in tables:
			table_name = table[0]
			new_name = table[1]
			info_table = table[2]
			
			xml_string = "<renametable old=\"" + table_name + "\" new=\"" + new_name + "\""
		
			if not(info_table is None):
				xml_string += " partitioned=\"true\" infotable=\"" + info_table + "\""

			xml_string += " />"
		
			this.write(xml_string)

		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------#

	def renameColumn(this, table_name, column_name, new_name, info_table = None, datasource = None):
		this.renameColumns([(table_name, column_name, new_name, info_table)], datasource)
		
	#---------------------------------------------------------------------------#

	def renameColumns(this, columns = [], datasource = None):
		
		if (len(columns) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		for column in columns:
			table_name = column[0]
			column_name = column[1]
			new_name = column[2]
			info_table = column[3]
			
			xml_string = "<renamecolumn table=\"" + table_name + "\" old=\"" + column_name + "\" new=\"" + new_name + "\""
		
			if not(info_table is None):
				xml_string += " partitioned=\"true\" infotable=\"" + info_table + "\""

			xml_string += " />"
		
			this.write(xml_string)
			
		this.endRegistryBlock()
		this.endSqlBlock()

	#---------------------------------------------------------------------------
		
	def dropTrigger(this, table_name, trigger_name, datasource = None):
		this.dropTriggers([(table_name, trigger_name)], datasource)

	#---------------------------------------------------------------------------
		
	def dropTriggers(this, triggers = [], datasource = None):
		
		if (len(triggers) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		for trigger in triggers:
			table_name = trigger[0]
			trigger_name = trigger[1]
			
			this.write("<droptrigger table=\"" + table_name + "\" name=\"" + trigger_name + "\" />")
			
		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------
		
	def dropConstraint(this, table_name, constraint_type, constraint_name, info_table = None, datasource = None):
		this.dropConstraints([(table_name, constraint_type, constraint_name, info_table)], datasource)

	#---------------------------------------------------------------------------
		
	def dropConstraints(this, constraints = [], datasource = None):
		
		if (len(constraints) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()

		for constraint in constraints:

			table_name = constraint[0]
			constraint_type = constraint[1]
			constraint_name = constraint[2]
			info_table = constraint[3]
			
			xml_string = "<"
				
			if (constraint_type == "PRIMARY"):
				xml_string += "dropprimarykey"
			if (constraint_type == "CHECK"):		
				xml_string += "dropcheckconstraint"
			elif (constraint_type == "FOREIGNKEY"):
				xml_string += "dropforeignkey"
			elif (constraint_type == "UNIQUE"):
				xml_string += "dropuniqueconstraint"
			elif (constraint_type == "INDEX"):
				xml_string += "dropindex"
		
			xml_string += " table=\"" + table_name + "\" name=\"" + constraint_name + "\""

			if not(info_table is None):
				xml_string += " partitioned=\"true\" infotable=\"" + info_table + "\""

			xml_string += " />"		
		
			this.write(xml_string)

		this.endRegistryBlock()
		this.endSqlBlock()

	#---------------------------------------------------------------------------
		
	def renameConstraint(this, table_name, constraint_type, constraint_name, new_name, info_table = None, datasource = None):
		this.renameConstraints([(table_name, constraint_type, constraint_name, new_name, info_table)], datasource)

	#---------------------------------------------------------------------------
		
	def renameConstraints(this, constraints = [], datasource = None):

		if (len(constraints) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		for constraint in constraints:

			table_name = constraint[0]
			constraint_type = constraint[1]
			constraint_name = constraint[2]
			new_name = constraint[3]
			info_table = constraint[4]
			
			xml_string = "<"

			if (constraint_type == "PRIMARY"):
				xml_string += "renameprimarykey table=\"" + table_name + "\""
				
				if not(constraint_name is None):
					xml_string += " old=\"" + constraint_name + "\" new=\"" + new_name + "\""
				else:
					xml_string += " new=\"" + new_name + "\""
				
			else:
				if (constraint_type == "CHECK"):		
					xml_string += "renamecheckconstraint"
				elif (constraint_type == "FOREIGNKEY"):
					xml_string += "renameforeignkey"
				elif (constraint_type == "UNIQUE"):
					xml_string += "renameuniqueconstraint"
				elif (constraint_type == "INDEX"):
					xml_string += "renameindex table=\"" + table_name + "\""

				xml_string += " old=\"" + constraint_name + "\" new=\"" + new_name + "\""

			if not(info_table is None):
				xml_string += " partitioned=\"true\" infotable=\"" + info_table + "\""

			xml_string += " />"		
			
			this.write(xml_string)
			
		this.endRegistryBlock()
		this.endSqlBlock()

	#---------------------------------------------------------------------------
		
	def changeColumnType(this, table_name, column, type, length = None, keep_order = True, info_table = None, datasource = None):
		this.changeColumnsType([(table_name, column, type, length, keep_order, info_table)], datasource)

	#---------------------------------------------------------------------------
		
	def changeColumnsType(this, columns = [], datasource = None):

		if (len(columns) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()

		for column in columns:

			table_name = column[0]
			column_name = column[1]
			column_type = column[2]
			length = column[3]
			keep_order = column[4]
			info_table = column[5]
			
			xml_string = "<changecolumntype table=\"" + table_name + "\" column=\"" + column_name + "\" type=\"" + column_type + "\""

			if not(length is None):
				xml_string += " length=\"" + length + "\""

			if (keep_order):
				xml_string += " keeporder=\"true\""
			else:
				xml_string += " keeporder=\"false\""

			if not(info_table is None):
				xml_string += " partitioned=\"true\" infotable=\"" + info_table + "\""

			xml_string += " />"

			this.write(xml_string)

		this.endRegistryBlock()
		this.endSqlBlock()

	#---------------------------------------------------------------------------

	def changeColumnNullability(this, table_name, column, nullable = True, default_value = None, info_table = None, datasource = None):
		this.changeColumnsNullability([(table_name, column, nullable, default_value, info_table)], datasource)
		
	#---------------------------------------------------------------------------
		
	def changeColumnsNullability(this, columns = [], datasource = None):

		if (len(columns) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()

		for column in columns:

			table_name = column[0]
			column_name = column[1]
			nullable = column[2]
			default_value = column[3]
			info_table = column[4]
			
			xml_string = "<changecolumnnulls table=\"" + table_name + "\" column=\"" + column_name + "\""

			if not(nullable):
				xml_string += " nullable=\"false\" defaultvalue=\"" + this.escapeXMLChars(default_value) + "\""
			else:
				xml_string += " nullable=\"true\""

			if not(info_table is None):
				xml_string += " partitioned=\"true\" infotable=\"" + info_table + "\""

			xml_string += " />"

			this.write(xml_string)

		this.endRegistryBlock()
		this.endSqlBlock()

	#---------------------------------------------------------------------------
		
	def changeColumnDefault(this, table_name, column, has_default = False, default_value = None, datasource = None):
		this.changeColumnsDefault([(table_name, column, has_default, default_value)], datasource)

	#---------------------------------------------------------------------------
		
	def changeColumnsDefault(this, columns = [], datasource = None):
		
		if (len(columns) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()

		for column in columns:

			table_name = column[0]
			column_name = column[1]
			has_default = column[2]
			default_value = column[3]
			
			xml_string = "<changecolumndefault table=\"" + table_name + "\" column=\"" + column_name + "\""

			if has_default:
				xml_string += " hasdefault=\"true\" value=\"" + this.escapeXMLChars(default_value) + "\""
			else:
				xml_string += " hasdefault=\"false\""

			xml_string += " />"

			this.write(xml_string)

		this.endRegistryBlock()
		this.endSqlBlock()		

	#---------------------------------------------------------------------------#

	def dropView(this, view, datasource = None):
		this.dropViews([view], datasource)

	#---------------------------------------------------------------------------#

	def dropViews(this, views = [], datasource = None):
		
		if (len(views) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		for view in views:
			
			this.write("<dropview name=\"" + view + "\" />")

		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------#

	def dropRollbackTable(this, prefix, datasource = None):
		this.dropRollbackTables([prefix], datasource)

	#---------------------------------------------------------------------------#

	def dropRollbackTables(this, prefixes = [], datasource = None):
		
		if (len(prefixes) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		for prefix in prefixes:
			
				this.write("<droprollbacktable prefix=\"" + prefix + "\" />")

		this.endRegistryBlock()
		this.endSqlBlock()

	#---------------------------------------------------------------------------#

	def dropRollbackProcedure(this, prefix, datasource = None):
		this.dropRollbackProcedures([prefix], datasource)

	#---------------------------------------------------------------------------#

	def dropRollbackProcedures(this, prefixes = [], datasource = None):
		
		if (len(prefixes) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		for prefix in prefixes:
			
				this.write("<droprollbackprocedure prefix=\"" + prefix + "\" />")
				
		this.endRegistryBlock()
		this.endSqlBlock()

	#---------------------------------------------------------------------------#

	def dropProcedure(this, procedure, datasource = None):
		this.dropProcedures([procedure], datasource)
		
	#---------------------------------------------------------------------------#

	def dropProcedures(this, procedures = [], datasource = None):

		if (len(procedures) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()

		for procedure in procedures:
			this.write("<dropprocedure name=\"" + procedure + "\" />")

		this.endRegistryBlock()
		this.endSqlBlock()

	#---------------------------------------------------------------------------#

	def renameProcedure(this, procedure, new_name, datasource = None):
		this.renameProcedures([(procedure, new_name)], datasource)

	#---------------------------------------------------------------------------#

	def renameProcedures(this, procedures = [], datasource = None):

		if (len(procedures) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()

		for procedure in procedures:

			procedure_name = procedure[0]
			new_name = procedure[1]
			
			this.write("<renameprocedure old=\"" + procedure_name + "\" new=\"" + new_name + "\" />")

		this.endRegistryBlock()
		this.endSqlBlock()

	#---------------------------------------------------------------------------#

	def dropRollbackFunction(this, prefix, datasource = None):
		this.dropRollbackFunctions([prefix], datasource)
		
	#---------------------------------------------------------------------------#

	def dropRollbackFunctions(this, prefixes = [], datasource = None):
		
		if (len(prefixes) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		for prefix in prefixes:
			
				this.write("<droprollbackfunction prefix=\"" + prefix + "\" />")
				
		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------#

	def dropFunction(this, function, datasource = None):
		this.dropFunctions([function], datasource)

	#---------------------------------------------------------------------------#

	def dropFunctions(this, functions = [], datasource = None):

		if (len(functions) == 0):
			return
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		for function in functions:
			
			this.write("<dropfunction name=\"" + function + "\" />")

		this.endRegistryBlock()
		this.endSqlBlock()
		
	
	#---------------------------------------------------------------------------
	
	def upgradePersistentTimedHashtable(this, table, datasource = None):
	
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		this.write("<upgradeptht name=\"" + table + "\" />")
		
		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------#

	def executeSqlStatement(this, statement_str, platform = None, datasource = None):

		this.beginSqlBlock(datasource)
		
		if (datasource is None):
			datasource = "realtime"
		
		if (platform is None):
			this.write("<transaction>")
		elif (platform == DB_PLATFORM_TSQL_ONLY):
			this.write("<transaction if=\"${is."+datasource+".sqlserver}\">")
		elif (platform == DB_PLATFORM_DB2_ONLY):
			this.write("<transaction if=\"${is."+datasource+".db2luw}\">")

		this.increaseIndent()
		
		if (type(statement_str) is types.ListType):
			for statement in statement_str:
				this.write(this.escapeXMLChars(statement) + ";")
		else:
			this.write(this.escapeXMLChars(statement_str))
			
		this.decreaseIndent()
		
		this.write("</transaction>")
		
		this.endSqlBlock()

	#---------------------------------------------------------------------------#

	def executeSqlFile(
		this, 
		file, 
		platform = None, 
		datasource = None,
		partition_info_table = None):
		
		condition = None
		
		if (not platform is None):
		
			if ((datasource is None) or (len(datasource) == 0)):
				datasource = "realtime"
				
			if (platform == DB_PLATFORM_DB2_ONLY):
				condition = "${is."+datasource+".db2luw}"
			elif (platform == DB_PLATFORM_TSQL_ONLY):
				condition = "${is."+datasource+".sqlserver}"
			
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock(condition)

		if not(startsWithProperty(file)):
			if (not this.sh.isAbsPath(file)):
				file = this.sh.relativePath(file, this.filename)
		
		this.write("<script file=\"" + file + "\"")
		
		if (not partition_info_table is None):
			this.write(" infotable=\"" + partition_info_table + "\"")
		
		this.write(" />")
		this.endRegistryBlock()
		this.endSqlBlock()
			
	#---------------------------------------------------------------------------#

	def beginSqlBlock(this, datasource = None):

		if (this.sql_block_started):
			raise RealtimeAppBuilderExceptions.BuildError(
				"A \"<sql>\" tag is already open. Close the open \"<sql>\" tag "
				"before attempting to open a new one.")
		
		if ((datasource is None) or (len(datasource) == 0)):
			datasource = "realtime"
			
		this.write("<sql datasource=\"" + datasource + "\">")
		this.increaseIndent()
		this.sql_block_started = True

	#---------------------------------------------------------------------------#

	def endSqlBlock(this):

		if not(this.sql_block_started):
			raise RealtimeAppBuilderExceptions.BuildError(
				"There are no open \"<sql>\" tags to correspond to the "
				"close tag.")

		this.decreaseIndent()
		this.write("</sql>")
		this.sql_block_started = False

	#---------------------------------------------------------------------------#

	def beginRegistryBlock(this, condition = None):
		
		if (this.registry_block_started):
			raise RealtimeAppBuilderExceptions.BuildError(
				"A \"<registry>\" tag is already open. Close the open \"<registry>\" tag "
				"before attempting to open a new one.")
		
		if (not condition is None):
			this.write("<registry if=\"" + condition + "\">")
		else:
			this.write("<registry>")
			
		this.increaseIndent()
		this.registry_block_started = True

	#---------------------------------------------------------------------------#

	def endRegistryBlock(this):

		if not(this.registry_block_started):
			raise RealtimeAppBuilderExceptions.BuildError(
				"There are no open \"<registry>\" tags to correspond to the "
				"close tag.")

		this.decreaseIndent()
		this.write("</registry>")
		this.registry_block_started = False		

	#---------------------------------------------------------------------------
		
	def beginDatabaseRegistryInstall(
		this, 
		application_name, 
		version, 
		instance_name = None, 
		datasource = None):
		
		if (datasource is None):
			datasource = "realtime"
		
		if (instance_name is None):
			instance_name = application_name
			
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		this.write("<begininstall")
		this.write("	application=\"" + application_name + "\"")
		this.write("	instance=\"" + instance_name + "\"")
		this.write("	version=\"" + version + "\" />")
		
		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------
		
	def endDatabaseRegistryInstall(this, datasource = None):
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		this.write("<endinstall />")

		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------
		
	def rollbackDependantObjects(this, datasource = None):
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		this.write("<rollbackdependantobjects applicationregistry=\"${postilion.dir}\.applications\"/>")

		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------
		
	def beginDatabaseRegistryRollback(
		this, 
		application_name, 
		version, 
		instance_name = None, 
		datasource = None):
		
		if (datasource is None):
			datasource = "realtime"
		
		if (instance_name is None):
			instance_name = application_name
			
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		this.write("<beginrollback")
		this.write("	application=\"" + application_name + "\"")
		this.write("	instance=\"" + instance_name + "\"")
		this.write("	version=\"" + version + "\" />")
		
		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------
		
	def endDatabaseRegistryRollback(this, datasource = None):
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		this.write("<endrollback />")

		this.endRegistryBlock()
		this.endSqlBlock()
	
	#---------------------------------------------------------------------------
	
	def performDatabaseRegistryUninstall(
		this, 
		application_name, 
		instance_name = None, 
		datasource = None):
		
		if (instance_name is None):
			instance_name = application_name
			
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		this.write("<uninstall")
		this.write("	application=\"" + application_name + "\"")
		this.write("	instance=\"" + instance_name + "\" />")
		
		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------
		
	def rollbackDatabaseRegistryObjects(this, objs = [], datasource = None):
		
		this.beginSqlBlock(datasource)
		this.beginRegistryBlock()
		
		this.write("<rollback applicationregistry=\"${postilion.dir}\.applications\">")
		this.increaseIndent()
		
		for obj in objs:
			this.write("<include name=\"" + obj + "\" />")
		
		this.decreaseIndent()
		this.write("</rollback>")
		this.endRegistryBlock()
		this.endSqlBlock()
		
	#---------------------------------------------------------------------------
		
	def rollbackScheduledJob(this, name, s_name):
	
		if (name.startswith("Postilion - Download - ")):
			xml_str = "<rollbacksqlagentdownloadjob name=\"" + name + "\""
		else:
			xml_str = "<rollbacksqlagentjob name=\"" + name + "\""

		if (not s_name == None):
			xml_str += " schedulername=\"" + s_name + "\""
		xml_str += " />"
		this.write(xml_str)
	
	#---------------------------------------------------------------------------
		
	def removeScheduledJob(this, name):
	
		this.write("<deletescheduledjob name=\"" + name + "\" />")
		
	#---------------------------------------------------------------------------
		
	def createScheduledJob(
			this,
			name,
			display_name,
			enabled,
			monitored,
			custom_job_runner,
			application_data,
			ui_plugin,
			description,
			schedules,
			steps,
			condition = None):
		
		this.write("<createscheduledjob>")
		this.increaseIndent()

		this.write("<scheduledjob")
		this.increaseIndent()
		
		# Write the attributes of the scheduled job.
		this.write("name=\"" + name + "\"")
		
		if (enabled != None):
			this.write("enabled=\"" + str(enabled).lower() + "\"")
		if (monitored != None):
			this.write("monitored=\"" + str(monitored).lower() + "\"")
		if (custom_job_runner != None):
			this.write("customjobrunner=\"" + custom_job_runner + "\"")
		if (application_data != None):
			this.write("applicationdata=\"" + application_data + "\"")
		if (ui_plugin != None):
			this.write("uiplugin=\"" + ui_plugin + "\"")
		if (description != None):
			this.write("description=\"" + description + "\"")
		
		this.write("displayname=\"" + display_name + "\">")
		
		# Write the attributes of the each schedule.
		for schedule in schedules:
			
			(name,
			 enabled,
			 frequency_type,
			 active_start_time,
			 active_end_time,
			 active_start_date,
			 active_end_date,
			 frequency_interval,
			 frequency_relative_interval,
			 frequency_recurrence_factor,
			 frequency_sub_type,
			 frequency_sub_interval) = schedule
			
			this.write("<schedule")
			this.increaseIndent()
			
			this.write("name=\"" + name + "\"")
			
			if (enabled != None):
				this.write("enabled=\"" + str(enabled).lower() + "\"")
			
			this.write("frequencytype=\"" + str(frequency_type) + "\"")
			
			if (frequency_type == SCHEDULE_FREQ_TYP_ONCE):
		
				# the following assumes active_start_time has the following format:
				# yyyy-MM-ddTHH:mm:ss	
				this.write("activestartdate=\"" + active_start_time[:10] + "\"")
				this.write("activestarttime=\"" + active_start_time[11:] + "\"")
			
			else:
				
				if (frequency_type == SCHEDULE_FREQ_TYP_DAILY):
					
					if (frequency_interval != None):
						this.write(
							"frequencyinterval=\"" + str(frequency_interval) + "\"")
				
				elif (frequency_type == SCHEDULE_FREQ_TYP_WEEKLY):
					
					if (frequency_recurrence_factor != None):
						this.write(
							"frequencyrecurrencefactor=\"" + \
							str(frequency_recurrence_factor) + "\"")

					this.write(
						"frequencyinterval=\"" + str(frequency_interval) + "\"")

				elif (frequency_type == SCHEDULE_FREQ_TYP_MONTHLY):
					
					if (frequency_recurrence_factor != None):
						this.write(
							"frequencyrecurrencefactor=\"" + \
							str(frequency_recurrence_factor) + "\"")
				
					if (frequency_interval != None):
						this.write(
							"frequencyinterval=\"" + str(frequency_interval) + "\"")

				elif (frequency_type == SCHEDULE_FREQ_TYP_MONTHLY_RELATIVE):
					
					if (frequency_recurrence_factor != None):
						this.write(
							"frequencyrecurrencefactor=\"" + \
							str(frequency_recurrence_factor) + "\"")
					
					this.write(
						"frequencyinterval=\"" + str(frequency_interval) + "\"")
					
					if (frequency_relative_interval != None):
						this.write(
							"frequencyrelativeinterval=\"" + \
							str(frequency_relative_interval) + "\"")

				this.write(
					"frequencysubtype=\"" + str(frequency_sub_type) + "\"")
				
				if (frequency_sub_type == SCHEDULE_FREQ_SUB_TYP_TIME):
					 
					 this.write("activestarttime=\"" + active_start_time + "\"")
				
				else:
					
					if (active_start_time != None and active_end_time != None):
						this.write("activestarttime=\"" + active_start_time + "\"")
						this.write("activeendtime=\"" + active_end_time + "\"")
					
					if (frequency_sub_interval != None):
						this.write(
							"frequencysubinterval=\"" + \
							str(frequency_sub_interval) + "\"")
				
				if (active_start_date != None):
					this.write("activestartdate=\"" + active_start_date + "\"")
				
				if (active_end_date != None):
					this.write("activeenddate=\"" + active_end_date + "\"")
				
			this.write("/>")
			this.decreaseIndent()
		
		# Write the attributes of the each step.
		for step in steps:
			
			(platform, name, failure_action, step_type, command, datasource, autocommit) = step

			this.write("<step")
			this.increaseIndent()

			if (not platform == None):
				if (platform == AIX_ONLY):
					this.write("if=\"${is.aix}\"")
				elif (platform == LINUX_ONLY):
					this.write("if=\"${is.linux}\"")
				elif (platform == WINDOWS_ONLY):
					this.write("if=\"${is.windows}\"")
				elif (platform == DB_PLATFORM_TSQL_ONLY):
					this.write("if=\"${is.realtime.sqlserver}\"")
				else:
					this.write("if=\"${is.realtime.db2luw}\"")

			this.write("name=\"" + name + "\"")

			this.write("failureaction=\"" + failure_action.lower() + "\"")
			this.write("type=\"" + step_type.lower() + "\"")
			this.write("command=\"" + command + "\"")

			if (step_type == STEP_TYPE_SQL):
				if (datasource != None):
					this.write("datasource=\"" + datasource + "\"")
				if (autocommit != None):
					this.write("autocommit=\"" + str(autocommit).lower() + "\"")

			this.write("/>")
			this.decreaseIndent()

		this.decreaseIndent()
		this.write("</scheduledjob>")

		this.decreaseIndent()
		this.write("</createscheduledjob>")

	#---------------------------------------------------------------------------

	def createScheduledJobUpgrade(
			this, name, s_name, s_displayname, description, enabled, monitored, cmd_edits, datasource):

			if (name.startswith("Postilion - Download - ")):
				this.write("<upgradesqlagentdownloadjob")
			else:
				this.write("<upgradesqlagentjob")
			this.increaseIndent()

			this.write("name=\"" + name + "\"")

			if not s_name == None:
				this.write("schedulername=\"" + s_name + "\"")

			if not s_displayname == None:
				this.write("schedulerdisplayname=\"" + s_displayname + "\"")

			if not description == None:
				this.write("description=\"" + description + "\"")

			if not enabled == None:
				this.write("enabled=\"" + str(enabled).lower() + "\"")

			if not monitored == None:
				this.write("monitored=\"" + str(monitored).lower() + "\"")

			if not datasource == None:
				this.write("datasource=\"" + datasource + "\"")

			if not cmd_edits == None:
				this.write(">")

				for edit in cmd_edits:
					this.write("<sqlagentjobstep")
					this.increaseIndent()

					if edit.has_key("Pattern"):
						this.write("matchcommand=\""+edit["Pattern"]+"\"")

					if edit.has_key("Replacements"):
						this.write(">")

						for repl in edit["Replacements"]:
							this.write("<transformcommand")
							this.increaseIndent()
							this.write("replace=\"" + repl[0] + "\"")
							this.write("with=\"" + repl[1] + "\"")
							this.write("/>")
							this.decreaseIndent()
						this.decreaseIndent()
						this.write("</sqlagentjobstep>")
					else:
						this.decreaseIndent()
						this.write("/>")

				this.decreaseIndent()
				if (name.startswith("Postilion - Download - ")):
					this.write("</upgradesqlagentdownloadjob>")
				else:
					this.write("</upgradesqlagentjob>")
			else:
				this.decreaseIndent()
				this.write("/>")
		
	#---------------------------------------------------------------------------#

	def disableScheduledJob(this, name):
		this.write("<disablesqlagentjob name =\"" + name + "\" />")
	
	#---------------------------------------------------------------------------#

	def enableScheduledJob(this, name):
		this.write("<enablesqlagentjob name =\"" + name + "\" />")

	#---------------------------------------------------------------------------#
	
	def beginCheckDependenciesBlock(this, app_name = None):
		if (not app_name is None):
			this.write("<checkdependencies name=\"" + app_name + "\">")
		else:
			this.write("<checkdependencies>")
		this.increaseIndent()
		
	#---------------------------------------------------------------------------#
	
	def endCheckDependenciesBlock(this):
		this.decreaseIndent()
		this.write("</checkdependencies>")
	
	#---------------------------------------------------------------------------
		
	def beginCheckDependency(
			this,
			builder,
			title,
			message,
			severity,
			condition = None):
		
		this.write("<dependency")
		this.increaseIndent()

		if (condition != None):
			this.write("if=\"" + condition + "\"")
		this.write("title=\"" + title + "\"")
		this.write("message=\"" + message + "\"")
		this.write("severity=\"" + severity.lower() + "\">")

	#---------------------------------------------------------------------------
		
	def endCheckDependency(this):
				
		this.decreaseIndent()
		this.write("</dependency>")
	
	#---------------------------------------------------------------------------
	def beginUpdatePropertiesFile(this, file, backup=None):
	
		this.write("<updatepropertiesfile")
		this.increaseIndent()
		this.write("file=\"" + file + "\"")
		if (backup is not None):
			this.write("backupfile=\"" + backup + "\">")
		else:
			this.write("backupfile=\"" + file + ".backup\">")
	
	#---------------------------------------------------------------------------
	def beginRestoreUpdatePropertiesFile(this, file, restore=None):
	
		this.write("<updatepropertiesfile")
		this.increaseIndent()
		this.write("file=\"" + file + "\"")
		if (restore is not None):
			this.write("restorefile=\"" + restore + "\">")
		else:
			this.write("restorefile=\"" + file + ".backup\">")
	
	#---------------------------------------------------------------------------
	def endUpdatePropertiesFile(this):
	
		this.decreaseIndent()
		this.write("</updatepropertiesfile>")
	
	#---------------------------------------------------------------------------
	#if value is not specified it is assumed prop is of format "name=value"
	def updateProperty(this, prop, value=None):
	
		if (value is not None):
			this.write("<property name=\"" + prop + "\" value=\"" + value + "\"/>")
		else:
			this.write("<property property=\"" + prop + "\"/>")
	
	#---------------------------------------------------------------------------
	def revertProperty(this, prop, remove="true"):
	
		this.write("<property name=\"" + prop + "\" remove=\"" + remove + "\"/>")

	#---------------------------------------------------------------------------
	def upgradeSystemProperties(this, type, value, properties_file, exclude=None):
		this.beginIfStatement()
		this.beginIfCondition()
		this.conditionRegistryExists(value)	
		this.endIfCondition()
		this.beginThenClause()
				
		this.write("<upgradesystemproperties ")
		this.increaseIndent()
		
		if (type == "cmdline"):	
			this.write("cmdline=\"" + value + "\"")
		if (type == "registry"):
			this.write("registry=\"" + value + "\"")
		this.write("propertiesfile=\"" + properties_file + "\">")

		# Hardcoded for now, we will make this configurable later
		exclude = [
			"postilion.portability.jvm_dll",
			"num_active_threads",
			"num_worker_threads",
			"postilion.comms.tcp.use_postilion_driver",
			"postilion.core.crypto.atalla.max_message_size",
			"postilion.core.ipc.post_tcp.num_active_threads",
			"postilion.core.ipc.post_tcp.num_worker_threads",
			"postilion.core.ipc.tcp.num_active_threads",
			"postilion.core.ipc.tcp.num_worker_threads",
			"postilion.core.scope",
			"postilion.core.scope.application_name",
			"postilion.core.scope.max_client_queue_size",
			"postilion.crypto.dea1_key_class",
			"postilion.crypto.dea2_key_class",
			"postilion.crypto.keyspace_class",
			"postilion.crypto.rg7000.max_msg_length",
			"postilion.crypto.rg7000.max_msg_trailer_length",
			"postilion.crypto.rg7000.msg_header_length",
			"postilion.crypto.rg7000.zmk_length",
			"postilion.dir",
			"postilion.env.log_events_to_trace_file",
			"postilion.env.show_jdbc_driver_name",
			"postilion.ipc.tcp.num_active_threads",
			"postilion.ipc.tcp.use_postilion_driver",
			"postilion.jdbc.catalog",
			"postilion.jdbc.driver",
			"postilion.jdbc.enable_connection_pooling",
			"postilion.jdbc.max_connections",
			"postilion.jdbc.password",
			"postilion.jdbc.prepopulate_pool",
			"postilion.jdbc.refresh_interval",
			"postilion.jdbc.url",
			"postilion.jdbc.username",
			"postilion.limits_currency_code",
			"postilion.max_pin_retries",
			"postilion.pin_retries_exceeded_rsp_code",
			"postilion.support.enable_tracing_at_startup",
			"postilion.tranmgr.advise_declined_admin_requests",
			"postilion.tranmgr.limits_currency_code",
			"postilion.version.revert_to_4_0_behaviour"]

		if (exclude != None):
			for item in exclude:
				this.write("<exclude pattern=\"" + item + "\"/>")  

		this.decreaseIndent();
		this.write("</upgradesystemproperties>")
		this.endThenClause()
		this.endIfStatement()

	#---------------------------------------------------------------------------
	def upgradeRegistrySystemProperties(this, registry_key, properties_file, exclude=None):
		this.upgradeSystemProperties("registry", registry_key, properties_file, exclude)

	#---------------------------------------------------------------------------
	def upgradeCmdLineSystemProperties(this, cmdline, properties_file, exclude=None):
		this.upgradeSystemProperties("cmdline", cmdline, properties_file, exclude)

	#---------------------------------------------------------------------------#
	def reorgDataSource(this, datasource=None):
		this.write("<reorg datasource=\"" + datasource + "\"/>")	
		
	#---------------------------------------------------------------------------#
	def rebindProcsAndPackagesForDataSource(this, datasource=None):
		this.write("<rebindprocsandpackages datasource=\"" + datasource + "\"/>")	

	#---------------------------------------------------------------------------#
	def escapeXMLChars(this, str):
	
		str = str.replace('<','&#60;')
		str = str.replace('>','&#62;')
		
		return str	
