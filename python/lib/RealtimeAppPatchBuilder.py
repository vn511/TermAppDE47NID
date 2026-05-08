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
import time
import types
import tempfile
import xml.dom.minidom
import shutil
import zipfile
import find
import sets

import win32api
import win32con

import RealtimeAppBuilderExceptions
import RealtimeAppInstallBuilder
import Shell
import RealtimeAppBuilder
import SQLSplitter
import EventRecorderTools
	
#==============================================================================#
# RealtimeAppPatchBuilder
#==============================================================================#
# Class for the building of patches for applications built against the Realtime 
# Framework SDK and Build Framework.
class RealtimeAppPatchBuilder(RealtimeAppBuilder.RealtimeAppBuilder):

	#---------------------------------------------------------------------------#
	def __init__(this, config):
		RealtimeAppBuilder.RealtimeAppBuilder.__init__(this, config)
	
	#===========================================================================#
	# Entry methods																				 #
	#===========================================================================#

	#---------------------------------------------------------------------------#
	# This method is the main entry for the PatchBuilder.
	def buildPatch(this, build_target=None, build_target_args=[]):	
		if (build_target == "process"):
			# This build target is intended to indicate that another process
			# is currently invoking an execFile(...) on the patch configuration
			# that called this method. All the external process is interested in
			# is the patch configuration so it is not necessary to perform any
			# actions.
			pass
		else:
		
			if build_target != None:
				if (build_target == "help" or
				    (not this.getProjectTargets().has_key(build_target))):
					this.printUsage()
					sys.exit(1)

			if (build_target == "impacts"):
				if (len(build_target_args) == 0):
					this.showImpacts()
				else:
					if(build_target_args[0] == "-debug"):
						# perform processing with debug
						this.showImpacts(True)
					else:
						this.printUsage()
						sys.exit(1)
					
			elif (build_target == "dependencies"):
				if (len(build_target_args) == 0):
					this.showDependencies()
				else:
					if(build_target_args[0] == "-debug"):
						# perform processing with debug
						this.showDependencies(True)
					else:
						this.printUsage()
						sys.exit(1)

			elif (build_target == "buildfile"):
				this.buildNewBuildFile()
			else:	
				this.buildProject(build_target, build_target_args)
	
	
	#---------------------------------------------------------------------------#
	def getFrameworkDescription(this):
		return "Provides a framework for building and packaging a Patch."	
				
	#---------------------------------------------------------------------------#
	# Prints the AppBuilder usage text.
	def printUsage(this):
		RealtimeAppBuilder.RealtimeAppBuilder.printUsage(this)
		
		print '------------------------------------------------------'
		print 'PATCH process note:'
		print ''
		print '(1) Make the patches build.py and list all the objects that it'
		print '    changed. i.e. no entries from a previous patches.'
		print '(2) Use the "buildfile" option to create a patch_build.py file.'
		print '(3) Correct any warnings or errors in the patch_build.py file.'
		print '(4) Backup the build.py file by renaming it to build_base.py file.'
		print '(5) Rename the patch_build.py file to build.py file.'
		print '(6) Now build the patch.'
		print ''
		print 'Note: The "impacts" and "dependencies" options may still be used'
		print '    to check the dependencies and impacts of a patch.'
		print '    The -debug flag may be specified should debug output be '
		print '    required for the patch dependency tracker when specifying these'
		print	'    options.'
		print ''
				
	#===========================================================================#
	# Patch initialization methods															 #
	#===========================================================================#
	
	#---------------------------------------------------------------------------#
	# Initializes and validates each of the configuration entries.
	def initConfig(this):
		
		try:
			this.initPatch()
			this.initBuildEnvironment()
			this.initProject()
			this.initRelease()
			this.initAffectedComponents()
			this.initAffectedServices()
			this.initDocumentation()
			this.initDataSource()
			this.initDatabase()
			this.initPatchContent()
			this.initConsoles()
			this.initPatchDocumentation()
			this.initEvents()
			this.initDatabaseFunctions()
			this.initStoredProcedures()			
			this.initDatabase() # called again to ensure proper format since 'initStoredProcedures', 'initDatabaseFunctions' and 'initEvents' can alter the "Database" configuration option
			this.initUninstall()
			this.initInstall()
			this.initDependencies()
			this.initPatchContentFinal()
		except RealtimeAppBuilderExceptions.ConfigError, error:
			this.logErrorAndExit(error)
			
	#---------------------------------------------------------------------------#
	# Initializes the "Patch" key.
	def initPatch(this):
			
		if (not this.config.has_key("Patch")):
			raise RealtimeAppBuilderExceptions.ConfigOptionMissing("Patch")
			
		patch_cfg = this.config["Patch"]
		
		# TODO: Check that only supported top-level configuration options have 
		# been specified
		
		#
		# Initialize the configuration keys
		#
		
		#
		# Patch number
		#
		if (not patch_cfg.has_key("Number")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Patch", "Number")
		
		if (not type(patch_cfg["Number"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"Number",
				"String")
				
		# The patch number is a 3 digit number padded to the left with zeroes.	
		patch_cfg["Number"] = "%03d" % int(patch_cfg["Number"])
		
		#
		# Target application name
		# 
		if (not patch_cfg.has_key("Application")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"Patch", 
				"Application")
		
		if (not type(patch_cfg["Application"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"Application",
				"String")
		
		#
		# Target application directory
		#
		if (not patch_cfg.has_key("AppDirectory")):
			patch_cfg["AppDirectory"] = \
				this.getApplicationDir(patch_cfg["Application"])
		
		if (not type(patch_cfg["AppDirectory"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"AppDirectory",
				"String")
		
		#
		# Target application version
		#
		if (not patch_cfg.has_key("AppVersion")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
				"Patch", 
				"AppVersion")
		
		# Attempt to create a PostilionVersion instance from the AppVersion. If
		# the version specified is malformed, then this will raise the
		# appropriate exception.
		
		app_version = this.newPostilionVersion(patch_cfg["AppVersion"], False)
		
		patch_cfg["AppVersion"] = app_version.getApplicationVersion()
		
		#
		# Patch build output directory
		#			
		if (not patch_cfg.has_key("BuildOutputDir")):
			patch_cfg["BuildOutputDir"] = ".\\build"
		
		#
		# Patch release directory
		#
		if (not patch_cfg.has_key("ReleaseDir")):
			patch_cfg["ReleaseDir"] = "Realtime"
			
		if (not type(patch_cfg["ReleaseDir"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"ReleaseDir",
				"String")
		
		#
		# Patch distributable output directory
		#
		if (patch_cfg.has_key("OutputDir") and 
			not type(patch_cfg["OutputDir"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"OutputDir",
				"String")
		
		#
		# Patch distributable output file
		#		
		if (patch_cfg.has_key("OutputFile") and 
			not type(patch_cfg["OutputFile"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"OutputFile",
				"String")
		
		#
		# Class file source
		#
		if (not patch_cfg.has_key("ClassFileSource")):
			patch_cfg["ClassFileSource"] = "..\\..\\..\\build\\classes"
			
		if (not type(patch_cfg["ClassFileSource"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"ClassFileSource",
				"String")
		
		#
		# (Collated) SQL script source
		#
		if (patch_cfg.has_key("DatabaseScriptsSource") and
			not type(patch_cfg["DatabaseScriptsSource"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"DatabaseScriptsSource",
				"String")
		
		#
		# Class file target
		#
		if (not patch_cfg.has_key("ClassFileTarget")):
			patch_cfg["ClassFileTarget"] = \
				this.sh.joinPaths(
					"${postilion.dir}", 
					patch_cfg["AppDirectory"], 
					"java", 
					"classes")
		
		if (not type(patch_cfg["ClassFileTarget"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"ClassFileTarget",
				"String")
		
		#
		# Patch template directory
		#
		if (not patch_cfg.has_key("TemplateDir")):
			patch_cfg["TemplateDir"] = this.sh.joinPaths(
				this.getRtfwResourcesDir(),
				"templates",
				"patches")
				
		if (not type(patch_cfg["TemplateDir"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"TemplateDir",
				"String")
		
		# TODO: Maybe map this onto some constants defined in AppBuilder.
		
		#
		# Patch class type indicator
		#
		if (not patch_cfg.has_key("PatchClassType")):
			patch_cfg["PatchClassType"] = "AUTO"
			
		if (not patch_cfg["PatchClassType"] in ["AUTO", "CUSTOM", "NONE"]):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(patch_cfg["PatchClassType"]) + "\" is an invalid value "
				"for \"PatchClassType\". The value must be one of \"AUTO\", "
				"\"CUSTOM\" or \"NONE\".")
		
		# Other patch class configuration options are only applicable if a
		# patch class is actually included.
		if (patch_cfg["PatchClassType"] in ["AUTO", "CUSTOM"]):
			
			#
			# Patch class template
			#
			if (not patch_cfg.has_key("PatchClassTemplate")):
				patch_cfg["PatchClassTemplate"] = this.sh.joinPaths(
					patch_cfg["TemplateDir"],
					"Patch.java")
			
			if (not type(patch_cfg["PatchClassTemplate"]) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Patch",
					"PatchClassTemplate",
					"String")
			
			#
			# Patch class source
			#	
			if not patch_cfg.has_key("PatchClassSource"):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Patch", 
					"PatchClassSource")
					
			if (not type(patch_cfg["PatchClassSource"]) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Patch",
					"PatchClassSource",
					"String")

			#
			# Patch class package
			#
			if not patch_cfg.has_key("PatchClassPackage"):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Patch", 
					"PatchClassPackage")
					
			if (not type(patch_cfg["PatchClassPackage"]) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Patch",
					"PatchClassPackage",
					"String")
			
			#
			# Patch class name
			#
			if (not patch_cfg.has_key("PatchClassName")):
				patch_cfg["PatchClassName"] = "Patch" + patch_cfg["Number"]
				
			if (not type(patch_cfg["PatchClassName"]) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Patch",
					"PatchClassName",
					"String")
		
		#
		# Class path entries to be used for patch class build
		#
		if (not patch_cfg.has_key("BuildClassPaths")):
			patch_cfg["BuildClassPaths"] = []
			
		if (not type(patch_cfg["BuildClassPaths"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"BuildClassPaths",
				"List")
		
		# Append the Realtime classes directory always since this is where the
		# version framework classes live.
		
		# TODO: Check that this is correct.
		patch_cfg["BuildClassPaths"].append(this.getRealtimeClassesDir())
		
		#
		# Patch description file
		#
		this.initPatchDescriptionFile()		
			
		#
		# Readme file type indicator
		#
		if (not patch_cfg.has_key("ReadMeFileType")):
			patch_cfg["ReadMeFileType"] = "AUTO"
			
		if (not patch_cfg["ReadMeFileType"] in ["AUTO", "CUSTOM", "NONE"]):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(patch_cfg["ReadMeFileType"]) + "\" is an invalid value "
				"for \"ReadMeFileType\". The value must be one of \"AUTO\", "
				"\"CUSTOM\" or \"NONE\".")
		
		# Other readme file configuration options are only applicable if a
		# readme file is actually included.
		if (patch_cfg["ReadMeFileType"] in ["AUTO", "CUSTOM"]):
		
			if (patch_cfg["ReadMeFileType"] == "AUTO"):
				
				#
				# Readme file template
				#
				if (not patch_cfg.has_key("ReadMeHTMLFileTemplate")):
					patch_cfg["ReadMeHTMLFileTemplate"] = this.sh.joinPaths(
						patch_cfg["TemplateDir"],
						"readme.html")
						
				if (not type(patch_cfg["ReadMeHTMLFileTemplate"]) is types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Patch",
						"ReadMeHTMLFileTemplate",
						"String")
				
				# No default txt template, default is to convert from html version

				if (patch_cfg.has_key("ReadMeTxtFileTemplate") and \
					 not type(patch_cfg["ReadMeTxtFileTemplate"]) is types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Patch",
						"ReadMeTxtFileTemplate",
						"String")
						
			if (patch_cfg["ReadMeFileType"] == "CUSTOM"):
				
				#
				# Readme file
				#
				if (not patch_cfg.has_key("ReadMeHTMLFile")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
						"Patch", 
						"ReadMeHTMLFile")
						
				if (not type(patch_cfg["ReadMeHTMLFile"]) is types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Patch",
						"ReadMeHTMLFile",
						"String")
						
				if (not patch_cfg.has_key("ReadMeTxtFile")):
					raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
						"Patch", 
						"ReadMeTxtFile")
						
				if (not type(patch_cfg["ReadMeTxtFile"]) is types.StringType):
					raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
						"Patch",
						"ReadMeTxtFile",
						"String")
			
			#
			# Readme output file
			#
			if (not patch_cfg.has_key("ReadMeHTMLOutputFile")):
				patch_cfg["ReadMeHTMLOutputFile"] = "readme.html"
				
			if (not type(patch_cfg["ReadMeHTMLOutputFile"]) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Patch",
					"ReadMeHTMLOutputFile",
					"String")
			
			if (not patch_cfg.has_key("ReadMeTxtOutputFile")):
				patch_cfg["ReadMeTxtOutputFile"] = "readme.txt"
				
			if (not type(patch_cfg["ReadMeTxtOutputFile"]) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Patch",
					"ReadMeTxtOutputFile",
					"String")
			
		#
		# Summary file template
		#
		if (not patch_cfg.has_key("SummaryTemplate")):
			patch_cfg["SummaryTemplate"] = this.sh.joinPaths(
				patch_cfg["TemplateDir"],
				"summary.txt")
			
		if (not type(patch_cfg["SummaryTemplate"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"SummaryTemplate",
				"String")		
		
		#
		# Wiki file template
		#
		if (not patch_cfg.has_key("WikiTemplate")):
			patch_cfg["WikiTemplate"] = this.sh.joinPaths(
				patch_cfg["TemplateDir"],
				"wiki.txt")
			
		if (not type(patch_cfg["WikiTemplate"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"WikiTemplate",
				"String")		
		
		#
		# Lynx style sheet
		#
		if (not patch_cfg.has_key("LynxStyleSheet")):
			patch_cfg["LynxStyleSheet"] = this.sh.joinPaths(
				patch_cfg["TemplateDir"],
				"lynx.lss")
			
		if (not type(patch_cfg["LynxStyleSheet"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"LynxStyleSheet",
				"String")		
		
		# TODO: Once the e-mail template has been decided upon, this can be put
		# back in, in some form.
		# E-mail template
		#
		#if (not patch_cfg.has_key("EmailTemplate")):
		#	patch_cfg["EmailTemplate"] = this.sh.joinPaths(
		#		patch_cfg["TemplateDir"],
		#		"email.txt")
		#
		#if (not type(patch_cfg["EmailTemplate"]) is types.StringType):
		#	raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
		#		"Patch",
		#		"EmailTemplate",
		#		"String")
		
		#
		# Data sources used during the installation of this patch
		#
		if (not patch_cfg.has_key("AffectedDataSources")):
			patch_cfg["AffectedDataSources"] = []
			
		if (not type(patch_cfg["AffectedDataSources"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"AffectedDataSources",
				"List")
		
		#
		# Target application version class
		#
		#TODO: Is this default correct?
		if (not patch_cfg.has_key("AppVersionClass")):
			patch_cfg["AppVersionClass"] = \
				"postilion.realtime."+patch_cfg["AppDirectory"].lower()+".Version"
		
		if (not type(patch_cfg["AppVersionClass"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"AppVersionClass",
				"String")
		
		#
		# Superseded patches
		#	
		if (not patch_cfg.has_key("PatchesSuperseded")):
			patch_cfg["PatchesSuperseded"] = []
		
		if (not type(patch_cfg["PatchesSuperseded"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"PatchesSuperseded",
				"List")
		
		initialized_patches_superseded = []
		
		for patch_number in patch_cfg["PatchesSuperseded"]:
			
			if (not type(patch_number) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid patch number, \"" + str(patch_number) + "\", detected "
					"in \"PatchesSuperseded\".")
			
			patch_number = "%03d" % int(patch_number)
			
			if (int(patch_number) >= int(patch_cfg["Number"])):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid patch number, \"" + str(patch_number) + "\", detected "
					"in \"PatchesSuperseded\". A patch cannot supersede itself, nor "
					"a patch newer than itself.")
				
			initialized_patches_superseded.append(patch_number)
		
		patch_cfg["PatchesSuperseded"] = initialized_patches_superseded
		
		#
		# JavaBasePackage
		#
		if (patch_cfg.has_key("JavaBasePackage") and
			not type(patch_cfg["JavaBasePackage"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(patch_cfg["JavaBasePackage"]) + "\" is not a valid "
				"package name for the \"JavaBasePackage\" key of the \"Patch\" "
				"configuration option. A string was expected.")
		
		#
		# BrandingStyle
		#
		if (patch_cfg.has_key("BrandingStyle")):
			if (type(patch_cfg["BrandingStyle"]) != types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
					"Patch",
					"BrandingStyle",
					"String")
		else:
			patch_cfg["BrandingStyle"] = "legacy"
	
	#---------------------------------------------------------------------------#
	# Initializes the "DescriptionFile" and "DescriptionFileContent" 
	# configuration options.
	def initPatchDescriptionFile(this):
		
		patch_cfg = this.config["Patch"]
		
		if (not patch_cfg.has_key("DescriptionFile")):
			patch_cfg["DescriptionFile"] = ".\\description.txt"
		
		if (not type(patch_cfg["DescriptionFile"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Patch",
				"DescriptionFile",
				"String")
		
		if (not this.sh.isFile(patch_cfg["DescriptionFile"])):
			raise RealtimeAppBuilderExceptions.ConfigFileMissing(
				"Patch",
				"DescriptionFile",
				patch_cfg["DescriptionFile"])
		
		patch_cfg["DescriptionFileContent"] = this.parsePatchDescriptionFile(
			patch_cfg["DescriptionFile"])
	
	#---------------------------------------------------------------------------#
	# Parses the patch description file.
	def parsePatchDescriptionFile(this, description_file_path):
			
		file = open(description_file_path, "r")
		
		list = None
		
		# TODO: Put in support for enforcing required fields. If the field is
		# not required but is empty then 'Not applicable' can be added as content.
		
		#
		# Supported sections in the description file
		#
		tags = this.getPatchDescriptionFileSections()
		
		content = {}
			
		#
		# Look for content for the supported sections
		# 
		for line in file:
			
			m = re.compile("--\\[(.*?)\\]+").search(line)
						
			if m is not None:
				tag = m.group(1)
				
				if (tags.has_key(tag)):
					key = tags[tag]
					list = []
					content[key] = list
				else:
					list = None
					this.logWarning("\"" + tag + "\" is an unrecognisable tag " +
						"in the patch description file \"" +  description_file_path + 
						"\".")					
			else:
				if (not list is None):
					list.append(line)
			
		file.close()
		
		#
		# Transform the lists of content strings into a single string.
		#
		for section in content:
			
			content_str = ""
			
			for line in content[section]:
				content_str += line
			
			content[section] = content_str.strip()
				
		return content
	
	#---------------------------------------------------------------------------#
	# Initializes the "AffectedComponents" configuration option.
	def initAffectedComponents(this):
		
		if (not this.config.has_key("AffectedComponents")):
			this.config["AffectedComponents"] = []
			
		if (not type(this.config["AffectedComponents"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"AffectedComponents", 
				"List")
		
		for component in this.config["AffectedComponents"]:
							
			if (not type(component) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(component) + "\" is not a valid "
					"component name in the \"AffectedComponents\" "
					"configuration option. A string value was expected.")

	#---------------------------------------------------------------------------#
	# Initializes the "AffectedServices" configuration option.
	def initAffectedServices(this):
		
		if (not this.config.has_key("AffectedServices")):
			this.config["AffectedServices"] = []
			
		if (not type(this.config["AffectedServices"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"AffectedServices", 
				"List")
		
		for service in this.config["AffectedServices"]:
							
			if (not type(service) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(service) + "\" is not a valid "
					"component name in the \"AffectedServices\" "
					"configuration option. A string value was expected.")
						
	#---------------------------------------------------------------------------#
	# Initializes the "StoredProcedures" configuration option.
	def initStoredProcedures(this):
		
		if (not this.config.has_key("StoredProcedures")):
			this.config["StoredProcedures"] = []
			
		if (not type(this.config["StoredProcedures"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"StoredProcedures", 
				"List")
			
		for datasource_tuple in this.config["StoredProcedures"]:
			
			if not((type(datasource_tuple) is types.TupleType) and 
				(len(datasource_tuple) >= 2)):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid database entry detected under the \"StoredProcedures\" "
					"configuration option. Each entry must be a 2-tuple of the form "
					"(\"<datasource name>\", [<list of stored procedures>])")
					
			datasource = datasource_tuple[0]
			datasource_stored_procedures = datasource_tuple[1]
			
			if (not type(datasource) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(datasource) + "\" is not a valid "
					"datasource name in the \"StoredProcedures\" configuration "
					"option. A string value was expected.")
				
			if (not type(datasource_stored_procedures) is types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(datasource_stored_procedures) + "\" is not a valid "
					"list of stored procedure names in the \"StoredProcedures\" "
					"configuration option. A list was expected.")
			
			datasource_stored_procedures_new = []
			
			while 1:
				try:
					# remove stored procedure from current list
					stored_procedure = datasource_stored_procedures.pop(0)
				except IndexError:
					break
				
				if (type(stored_procedure) is types.StringType):
					# interpret string value as platform-independent
					datasource_stored_procedures_new.append(
						(stored_procedure, RealtimeAppBuilder.ALL_PLATFORMS))
					
				elif (type(stored_procedure) is types.TupleType):
					if (len(stored_procedure) != 2):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(stored_procedure) + "\" is not a valid "
							"stored procedure specifier in the "
							"\"StoredProcedures\" configuration option. A "
							"string or tuple with 2 elements was expected.")
						
					if (not type(stored_procedure[0]) is types.StringType):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(stored_procedure[0]) + "\" is not a "
							"valid stored procedure name in the "
							"\"StoredProcedures\" configuration option. A "
							"string value was expected.")
						
					if (not stored_procedure[1] in [RealtimeAppBuilder.ALL_PLATFORMS, RealtimeAppBuilder.DB_PLATFORM_TSQL_ONLY, RealtimeAppBuilder.DB_PLATFORM_DB2_ONLY]):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(stored_procedure[1]) + "\" is not a "
							"valid stored procedure platform specifier in the "
							"\"StoredProcedures\" configuration option. A "
							"platform specifier (e.g. RealtimeAppBuilder."
							"DB_PLATFORM_TSQL_ONLY) was expected.")
						
					datasource_stored_procedures_new.append(stored_procedure)
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(stored_procedure) + "\" is not a valid "
						"stored procedure specifier in the \"StoredProcedures\" "
						"configuration option. A string or tuple with 2 "
						"elements was expected.")			
					
			# replace stored proc options
			datasource_stored_procedures.extend(datasource_stored_procedures_new)
			
			if (this.config["Patch"].has_key("DatabaseScriptsSource")):
				# include the stored proc SQL script directory in the
				# "SourceDirs" option for this data source, and ensure that the
				# files generated in the "collated" directory are included in
				# the "Content" configuration option
				this.includeDataSourceDirs(
					datasource,
					[(this.getAutoGeneratedSqlDirectory(datasource),
					RealtimeAppBuilder.INCLUDE_NO_RECURSE)],
					"the stored procedures build directory")
				this.includeSqlFiles(
					datasource,
					[(this.sh.joinPaths(
						this.config["BuildEnvironment"]["OutputDir"],
						"sql",
						"collated",
						"dbscript_%s_auto_gen_procedures.*" % datasource),)])
				
	#---------------------------------------------------------------------------#
	# Initializes the "DatabaseFunctions" configuration option.
	def initDatabaseFunctions(this):
		
		if (not this.config.has_key("DatabaseFunctions")):
			this.config["DatabaseFunctions"] = []
			
		if (not type(this.config["DatabaseFunctions"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigOptionTypeInvalid(
				"DatabaseFunctions", 
				"List")
		
		if ((len(this.config["DatabaseFunctions"]) > 0) and
			(not this.config["Patch"].has_key("DatabaseScriptsSource"))):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Patch",
				"DatabaseScriptsSource")
		
		for datasource_tuple in this.config["DatabaseFunctions"]:
			if not((type(datasource_tuple) is types.TupleType) and 
				(len(datasource_tuple) >= 2)):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid database entry detected under the \"DatabaseFunctions\" "
					"configuration option. Each entry must be a 2-tuple of the form "
					"(\"<datasource name>\", [<list of database functions>])")
					
			datasource = datasource_tuple[0]
			datasource_functions = datasource_tuple[1]
			
			if (not type(datasource) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(datasource) + "\" is not a valid "
					"datasource name in the \"DatabaseFunctions\" configuration "
					"option. A string value was expected.")
				
			if (not type(datasource_functions) is types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(datasource_functions) + "\" is not a valid "
					"list of database functions in the \"DatabaseFunctions\" "
					"configuration option. A list was expected.")
			
			datasource_functions_new = []
			
			while 1:
				try:
					# remove function from current list
					function = datasource_functions.pop(0)
				except IndexError:
					break
				
				if (type(function) is types.StringType):
					# interpret string value as platform-independent
					datasource_functions_new.append(
						(function, RealtimeAppBuilder.ALL_PLATFORMS))
					
				elif (type(function) is types.TupleType):
					if (len(function) != 2):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(function) + "\" is not a valid "
							"database function specifier in the "
							"\"DatabaseFunctions\" configuration option. A "
							"string or tuple with 2 elements was expected.")
						
					if (not type(function[0]) is types.StringType):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(function[0]) + "\" is not a valid "
							"database function name in the \"DatabaseFunctions\" "
							"configuration option. A string value was expected.")
						
					if (not function[1] in [RealtimeAppBuilder.ALL_PLATFORMS, RealtimeAppBuilder.DB_PLATFORM_TSQL_ONLY, RealtimeAppBuilder.DB_PLATFORM_DB2_ONLY]):
						raise RealtimeAppBuilderExceptions.ConfigError(
							"\"" + str(function[1]) + "\" is not a valid "
							"database function platform specifier in the "
							"\"DatabaseFunctions\" configuration option. A "
							"platform specifier (e.g. RealtimeAppBuilder."
							"DB_PLATFORM_TSQL_ONLY) was expected.")
						
					datasource_functions_new.append(function)
				else:
					raise RealtimeAppBuilderExceptions.ConfigError(
						"\"" + str(function) + "\" is not a valid "
						"database function specifier in the \"DatabaseFunctions\" "
						"configuration option. A string or tuple with 2 "
						"elements was expected.")			
					
			# replace database function options
			datasource_functions.extend(datasource_functions_new)
			
			# include the database function SQL script directory in the
			# "SourceDirs" option for this data source, and ensure that the
			# files generated in the "collated" directory are included in the
			# "Content" configuration option
			this.includeDataSourceDirs(
				datasource,
				[(this.getAutoGeneratedSqlDirectory(datasource),
				RealtimeAppBuilder.INCLUDE_NO_RECURSE)],
				"the database functions build directory")
			this.includeSqlFiles(
				datasource,
				[(this.sh.joinPaths(
					this.config["BuildEnvironment"]["OutputDir"],
					"sql",
					"collated",
					"dbscript_%s_auto_gen_functions.*" % datasource),)])
			
	#===========================================================================#
	# Initialization method overrides														 #
	#===========================================================================#

	#---------------------------------------------------------------------------#
	# Initializes the patch build environment configuration.
	def initBuildEnvironment(this):
		
		if (not this.config.has_key("BuildEnvironment")):
			this.config["BuildEnvironment"] = {}
		
		this.config["BuildEnvironment"]["OutputDir"] = \
			this.config["Patch"]["BuildOutputDir"]
		
		RealtimeAppBuilder.RealtimeAppBuilder.initBuildEnvironment(this)
		
	#---------------------------------------------------------------------------#
	# Initializes the patch project configuration.
	def initProject(this):
		
		if (not this.config.has_key("Project")):
			this.config["Project"] = {}
		
		this.config["Project"]["Name"] = this.config["Patch"]["Application"]
		
		if (this.config["Patch"].has_key("BuildNumber")):
			this.config["Project"]["BuildNumber"] = this.config["Patch"]["BuildNumber"]
			
		this.config["Project"]["Version"] = \
			this.config["Patch"]["AppVersion"] + "." + this.config["Patch"]["Number"]
		
		# The version template file is not required for patches.
		this.config["Project"]["VersionTemplateFile"] = None
		
		this.config["Project"]["BrandingStyle"] = this.config["Patch"]["BrandingStyle"]
		
		RealtimeAppBuilder.RealtimeAppBuilder.initProject(this)

	#---------------------------------------------------------------------------#
	# Initializes the project version keys.
	def initProjectVersion(this):
		version_str = this.config["Project"]["Version"]

		version = this.newPostilionVersion(version_str)
		
		this.config["Project"]["Version"] =	version.getApplicationVersion() + \
			"." +	this.config["Project"]["BuildNumber"]
								
		this.config["Project"]["MajorVersion"] = version.major_version
		this.config["Project"]["MinorVersion"] = version.minor_version
		this.config["Project"]["ServicePack"] = version.sp_version
		this.config["Project"]["Patch"] = version.patch_version
		
		this.config["Project"]["RtfwVersion"] = None
	
		return version
		
	#---------------------------------------------------------------------------#
	# Initializes a "ClassFiles" content section operation.
	def initContentClassFiles(this, class_files_content = []):
	
		class_files_list = []
					
		if (type(class_files_content) is types.ListType):
			for operation in class_files_content:
				if ((type(operation) is types.TupleType) and
					 (len(operation) >= 1)):
					operation_type = operation[0]
					
					if (operation_type == "INSTALL"):
						
						if (len(operation) == 2):
							class_file = operation[1]
							source = this.config["Patch"]["ClassFileSource"]
							target = this.config["Patch"]["ClassFileTarget"]
							
						elif (len(operation) == 4):
							class_file = operation[1]
							source = operation[2]
							target = operation[3]

						else:
							raise RealtimeAppBuilderExceptions.ConfigError(
								"\"" + str(operation) + "\" is not a valid install "
								"class file content operation. Each class file "
								"content operation must consist of either a 2-tuple "
								"of the form (\"INSTALL\", <class file>) or a "
								"4-tuple of the form (\"INSTALL\", <class file>, "
								"<class file source>, <class file target>)")
						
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
				"Invalid content section \"ClassFiles\" entry detected. Each "
				"\"ClassFiles\" entry must consist of a 2-tuple "
				"of the form (\"ClassFiles\", [<list of class file content "
				"operations>]")

		return class_files_list
	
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
		
		patch_cfg = this.config["Patch"]
		
		application_name = patch_cfg["Application"]
		patch_number = patch_cfg["Number"]
		
		#
		# Check that the application this patch applies to is installed.
		#
		this.config["Dependencies"].append(
			{
				"Title"				: \
					"Required " + application_name + " version not installed.",
				"Message"			: \
					"Setup has detected that the required " + application_name +
					" version is not installed. Version " + patch_cfg["AppVersion"] +
					" must be installed.",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"APPLICATION",
						(
							"${postilion.dir}\.applications",
							application_name,
							patch_cfg["AppVersion"]
						)
					)
			})
		
		#	
		# Check that this patch isn't already installed. The dependency check
		# will pass if either the target application is not installed or the
		# patch is not installed for the target application. If the target
		# application is not installed, then the above dependency check will 
		# fail.
		#
		this.config["Dependencies"].append(
			{
				"Title"				: \
					application_name + " " + patch_cfg["AppVersion"] + " Patch " + 
					patch_number + " already installed.",
				"Message"			: \
					"Setup has detected that Patch " + patch_number + " for " +
					application_name + " " + patch_cfg["AppVersion"] + " is " +
					"already installed.",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"OR",
						[
							(
								"${target.application.exists}", 
								"EXPRESSION_FALSE",
							),
							("NOT",
								[
									(
										"APPLICATION",
										(
											"${postilion.dir}\.applications",
											application_name,
											None,
											None,
											None,
											None,
											None,
											patch_number
										)
									)
								]
							)
						]
					)
			})
		
		#
		# Check that no superseding patches are already installed.
		#
		this.config["Dependencies"].append(
			{
				"Title"				: \
					"Installed patches supersede Patch " + patch_number + ".",
				"Message"			: \
					"Setup has detected that the following patches " +
					"are installed and supersede patch " + patch_number + " for " +
					application_name + " " + patch_cfg["AppVersion"] + ":" +
					" ${dependants.patch."+patch_number+"} ",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"DEPENDENTPATCHES",
						(
							"${postilion.dir}\.applications",
							application_name,
							patch_number
						)
					)
			})
		
		#
		# Check if Audit Trail is enabled if Realtime datasource is affected
		#
		if (this.config["Patch"].has_key("AffectedDataSources") 
			and "realtime" in this.config["Patch"]["AffectedDataSources"]):
			
			this.config["Dependencies"].append(
			{
				"Condition"			: "${is.server}",
				"Title"				: "Realtime Audit Trail Enabled",
				"Message"			: \
					"The Audit Trail is currently enabled on the Realtime "
					"server. It must be disabled before continuing.",
				"Severity"			: "Error",
				"DependencyCheck"	: \
				(
					"NOT",
					(
						"AUDIT_TRAIL_ENABLED", 
						"realtime",
					)
				),
			})
		
		#
		# Inform that the affected services must be restarted after applying the
		# patch.
		#
		for service in this.config["AffectedServices"]:
			this.config["Dependencies"].append(
				{
					"Title"				: \
						service + " service active.",
					"Message"			: \
						"The " + service + " service is still active. Ensure " +
						"that this service is restarted after this patch has been " +
						"applied.",
					"Severity"			: "Info",
					"DependencyCheck"	: \
						(
							"SERVICE",
							service,
							"STOPPED",
						)
				})
		
		this.validateDependencies(this.config["Dependencies"])
	
	#---------------------------------------------------------------------------#
	# Initializes the patch documentation configuration.
	def initDocumentation(this):
		
		if (not this.config.has_key("Documentation")):
			this.config["Documentation"] = {}
			
		#
		# It is not necessary to initialize readme documentation if custom readme 
		# files are going to be provided by the developer or if no readme files 
		# are to be included.
		#
		
		if (this.config["Patch"]["ReadMeFileType"] == "AUTO"):
					
			if (len(this.config["AffectedComponents"]) == 0):
				affected_components_html = "<EM>None</EM>"
				affected_components_txt = "None"
			else:
			
				affected_components_html = "<LI><P>" + this.config["AffectedComponents"][0] + "</P>";
				affected_components_txt = this.config["AffectedComponents"][0]
				
				for component in this.config["AffectedComponents"][1:]:
					affected_components_html += "<LI><P>" + component + "</P>";
					affected_components_txt += "\n" + component
								
			if (len(this.config["AffectedServices"]) == 0):
				affected_services_html = "<EM>None</EM>"
				affected_services_txt = "None"
			else:
			
				affected_services_html = "<LI><P>" + this.config["AffectedServices"][0] + "</P>";
				affected_services_txt = this.config["AffectedServices"][0]
				
				for service in this.config["AffectedServices"][1:]:
					affected_services_html += "<LI><P>" + service + "</P>";
					affected_services_txt += "\n" + service
			
			# The title of each issue addressed by the patch must appear on a new line. 
			# Insert HTML breaks in the appropriate spot when doing the replacement in the
			# file.
			html_title = string.replace(this.getDescriptionFileSection("TITLE"), "\n", "<BR>")
			
			this.config["Patch"]["DescriptionFileContent"]["HTMLReplacementsMap"] = \
				[
					("__PATCH_NUMBER__",this.config["Patch"]["Number"]),
					("__BUILD_NUMBER__",this.config["Project"]["BuildNumber"]),
					("__APPLICATION__", this.config["Patch"]["Application"]),
					("__APPLICATION_DIR__", this.config["Patch"]["AppDirectory"]),
					("__VERSION__", this.config["Patch"]["AppVersion"]),
					("__TITLE__", html_title),
					# Urgency
					("__SYMPTOMS__", this.getDescriptionFileSection("SYMPTOMS")),
					("__CAUSE__", this.getDescriptionFileSection("CAUSE")),
					("__AFFECTED_COMPONENTS__", affected_components_html),
					("__AFFECTED_SERVICES__", affected_services_html),
					("__WORKAROUND__", this.getDescriptionFileSection("WORKAROUND")),
					("__SCOPE__", this.getDescriptionFileSection("SCOPE")),
					("__ADDITIONAL_INFORMATION__", this.getDescriptionFileSection("ADDITIONAL_INFO")),
					("__ARCHIVE_NAME__", this.getReleaseArchiveName(None)),
					("__RELEASE_DATE__",	time.strftime ("%d %B %Y", time.localtime (time.time()))),
					("__VERSION_CLASS__", this.config["Patch"]["AppVersionClass"]),
				]
						
			this.config["Patch"]["DescriptionFileContent"]["TxtReplacementsMap"] = \
				[
					("__PATCH_NUMBER__",this.config["Patch"]["Number"]),
					("__BUILD_NUMBER__",this.config["Project"]["BuildNumber"]),
					("__APPLICATION__", this.config["Patch"]["Application"]),
					("__APPLICATION_DIR__", this.config["Patch"]["AppDirectory"]),
					("__VERSION__", this.config["Patch"]["AppVersion"]),
					("__TITLE__", this.getDescriptionFileSection("TITLE")),
					# Urgency
					("__SYMPTOMS__", this.getDescriptionFileSection("SYMPTOMS")),
					("__CAUSE__", this.getDescriptionFileSection("CAUSE")),
					("__AFFECTED_COMPONENTS__", affected_components_txt),
					("__AFFECTED_SERVICES__", affected_services_txt),
					("__WORKAROUND__", this.getDescriptionFileSection("WORKAROUND")),
					("__SCOPE__", this.getDescriptionFileSection("SCOPE")),
					("__ADDITIONAL_INFORMATION__", this.getDescriptionFileSection("ADDITIONAL_INFO")),
					("__ARCHIVE_NAME__", this.getReleaseArchiveName(None)),
					("__RELEASE_DATE__",	time.strftime ("%d %B %Y", time.localtime (time.time()))),
					("__VERSION_CLASS__", this.config["Patch"]["AppVersionClass"]),
				]
			
			#
			# Construct a documentation configuration for the readme.html file.
			# The methods on RealtimeAppBuilder will be used to build the 
			# html file appropriately.
			#
			
			(readme_html_template_dir, readme_html_template) = \
				this.sh.splitPath(this.config["Patch"]["ReadMeHTMLFileTemplate"])
				
			readme_cfg = \
				{
					"Name"			: "Readme",
					"Type"			: "HTML",
					"SourceDir"		: readme_html_template_dir,
					"Project"		: readme_html_template,
					"Replacements"	: 
						{
							"Files"	: [readme_html_template],
							"Map"		: this.config["Patch"]["DescriptionFileContent"]["HTMLReplacementsMap"]
						}
				}
			
			this.config["Documentation"]["Readme"] = readme_cfg
		
		RealtimeAppBuilder.RealtimeAppBuilder.initDocumentation(this)
		
	#---------------------------------------------------------------------------#
	# Initializes the "Database" configuration option.
	def initDatabase(this):
	
		if (not this.config.has_key("Database")):
				return
				
		datasources = []
		
		this.formatDatabase()
			
		for database_tuple in this.config["Database"]:
			if not((type(database_tuple) is types.TupleType) and
					 (len(database_tuple) >= 2)):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"Invalid database entry detected under the database "
					"configuration option. Each entry must be a 2-tuple of the form "
					"(\"<datasource name>\", {<dictionary of database configuration keys>})")
			
			datasource = database_tuple[0]
			
			if (datasource in datasources):
				raise RealtimeAppBuilderExceptions.ConfigError("Duplicate entry for "
					"datasource \"" + datasource + "\" detected under the database "
					"configuration option. Only one entry per datasource is allowed.")
			
			datasources.append(datasource)
			
			# If this datasource isn't mentioned in the list of affected 
			# datasources, then throw an exception to say that it must be listed there.
			if (not datasource in this.config["Patch"]["AffectedDataSources"]):
				raise RealtimeAppBuilderExceptions.ConfigError("[\"Database\"][\"" + datasource + "\"] specified, but [\"Patch\"][\"AffectedDataSources\"] does not contain it!")
			
			db_cfg = database_tuple[1]
			
			# TODO: Comment about SQLDocs and patches.
			
			if (not db_cfg.has_key("Stylesheet")):
				db_cfg["Stylesheet"] = "MosaicHelp.css"
					
			if (not db_cfg.has_key("SourceDirs")):
				db_cfg["SourceDirs"] = [(".\\sql", RealtimeAppBuilder.INCLUDE_RECURSE)]
				
			if (not db_cfg.has_key("SourceFiles")):
				db_cfg["SourceFiles"] = []
			
			if (not db_cfg.has_key("UpgradeData")):
				db_cfg["UpgradeData"] = []
			
			# Set up the rollback object group property.
			db_cfg["RollbackObjectGroup"] = \
				"rb${application.name.hash}" + "_" + \
				this.getApplicationVersionString() + "${patch.number}"
							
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
					
			if not(db_cfg.has_key("AcceptPortabilityWarnings")):
				db_cfg["AcceptPortabilityWarnings"] = False
				
			if (type(db_cfg["SourceDirs"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "SourceDirs", "List")

			if (type(db_cfg["SourceFiles"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "SourceFiles", "List")

			if (type(db_cfg["UpgradeData"]) != types.ListType):
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid("[\"Database\"][\"" + datasource + "\"]", "UpgradeData", "List")
			
			db_cfg["RollbackObjects"] = this.initDatabaseRollbackContent(
				db_cfg["RollbackObjects"])
			
	#---------------------------------------------------------------------------#
	# Initialize the "Content" configuration option.
	def initPatchContent(this):
		
		if (not this.config.has_key("Content")):
			return
		
		this.config["Content"] = this.initContent(this.config["Content"])
		
	#---------------------------------------------------------------------------#
	# Finalize the "Content" configuration option.
	def initPatchContentFinal(this):
		
		if (not this.config.has_key("Content")):
			return
		
		this.initPatchContent()
		
		for item in this.config["Content"]:
			
			content_type = item[0]
			
			if (content_type == "SQL"):
				
				conditionals = item[2]
				
				conditionals.append(
						(
							"${is.principal.server}",
							"EXPRESSION_TRUE"
						)
					)
				
				conditionals = this.initConditionals(conditionals)
				
	#---------------------------------------------------------------------------#
	# Initialize the "Install" configuration option.
	def initInstall(this):
		
		if (not this.config.has_key("Install")):
			this.config["Install"] = [{}]
		
		# BUG: Validate that we only have a single install
		# We only support a single installation configuration for patches.
		patch_install_cfg = this.config["Install"][0]
		
		if (not patch_install_cfg.has_key("Name")):
			patch_install_cfg["Name"] = "Patch " + this.config["Patch"]["Number"]
		
		if (not type(patch_install_cfg["Name"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Install",
				"Name",
				"String")
				
		if (not patch_install_cfg.has_key("ProjectFile")):
			patch_install_cfg["ProjectFile"] = this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],     
				"install",                               
				patch_install_cfg["Name"].replace(" ", "_").lower(),
				"packaging",                               
				"realtimeapp_patch.xml")
		
		if (not type(patch_install_cfg["ProjectFile"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Install",
				"ProjectFile",
				"String")
			
		# In general, patches do not require user input during install.
		if (not patch_install_cfg.has_key("ResponseFileRequired")):
			patch_install_cfg["ResponseFileRequired"] = False
			
		RealtimeAppBuilder.RealtimeAppBuilder.initInstall(this)
		
		# "ProjectEdition" has no meaning for patches. It is removed here if it
		# was setup by the developer or by RealtimeAppBuilder.initInstall(...).
		if (patch_install_cfg.has_key("ProjectEdition")):
			del patch_install_cfg["ProjectEdition"]
		
	#---------------------------------------------------------------------------#
	# Initialize the "Uninstall" configuration option.
	def initUninstall(this):
	
		if (not this.config.has_key("Uninstall")):
			this.config["Uninstall"] = [{}]
		
		# BUG: Validate that we only have a single install
		# We only support a single uninstall configuration for patches.
		patch_uninstall_cfg = this.config["Uninstall"][0]
		
		if (not patch_uninstall_cfg.has_key("ProjectFile")):
			patch_uninstall_cfg["ProjectFile"] = this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],     
					"uninstall",                               
					"packaging",                               
					"realtimeapp_patch_uninstall.xml")
		
		if (not type(patch_uninstall_cfg["ProjectFile"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
				"Uninstall",
				"ProjectFile",
				"String")
		
		RealtimeAppBuilder.RealtimeAppBuilder.initUninstall(this)

	#---------------------------------------------------------------------------#
	# Initialize the patch uninstall dependencies configuration.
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
		
		application_name = this.config["Patch"]["Application"]
		application_version = this.config["Patch"]["AppVersion"]
		patch_number = this.config["Patch"]["Number"]
				
		#
		# Ensure that this patch has not been superseded.
		#
		uninstall_cfg["Dependencies"].append(
			{
				"Title"				: \
					"Installed patches supersede Patch " + patch_number + ".",
				"Message"			: \
					"Setup has detected that the following patches " +
					"are installed and supersede patch " + patch_number + " for " +
					application_name + " " + application_version + ":" +
					" ${dependants.patch."+patch_number+"} ",
				"Severity"			: "Critical",
				"DependencyCheck"	: \
					(
						"DEPENDENTPATCHES",
						(
							"${postilion.dir}\.applications",
							application_name,
							patch_number
						)
					)
			})
			
		#
		# Check if Audit Trail is enabled if Realtime datasource is affected
		#
		if (this.config["Patch"].has_key("AffectedDataSources") 
			and "realtime" in this.config["Patch"]["AffectedDataSources"]):
			
			uninstall_cfg["Dependencies"].append(
			{
				"Condition"			: "${is.server}",
				"Title"				: "Realtime Audit Trail Enabled",
				"Message"			: \
					"The Audit Trail is currently enabled on the Realtime "
					"server. It must be disabled before continuing.",
				"Severity"			: "Error",
				"DependencyCheck"	: \
				(
					"NOT",
					(
						"AUDIT_TRAIL_ENABLED", 
						"realtime",
					)
				),
			})
			
		#
		# Inform that the affected services must be restarted after removing the
		# patch.
		#
		for service in this.config["AffectedServices"]:
			uninstall_cfg["Dependencies"].append(
				{
					"Title"				: \
						service + " service active.",
					"Message"			: \
						"The " + service + " service is still active. Ensure " +
						"that this service is restarted after this patch has been " +
						"removed.",
					"Severity"			: "Info",
					"DependencyCheck"	: \
						(
							"SERVICE",
							service,
							"STOPPED",
						)
		})

		this.validateDependencies(uninstall_cfg["Dependencies"])
	
	#---------------------------------------------------------------------------#
	# Initialize the "Release" configuration option.
	def initRelease(this):
	
		if (not this.config.has_key("Release")):
			this.config["Release"] = {}
		
		release_cfg = this.config["Release"]
		
		if (not release_cfg.has_key("Packaging")):
			release_cfg["Packaging"] = []
		
		patch_install_output = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"install",                               
			("Patch " + this.config["Patch"]["Number"]).replace(" ", "_").lower())
		
		patch_build_output = this.config["BuildEnvironment"]["OutputDir"]
		
		release_cfg["Packaging"] = \
			[
				(RealtimeAppBuilder.WINDOWS_ONLY, this.sh.joinPaths(patch_install_output, "setup.exe"), "setup.exe"),
				(RealtimeAppBuilder.WINDOWS_ONLY, this.sh.joinPaths(patch_install_output, "setupc.exe"), "setupc.exe"),
				(RealtimeAppBuilder.LINUX_ONLY, this.sh.joinPaths(patch_install_output, "setup"), "setup"),
				(RealtimeAppBuilder.LINUX_ONLY, this.sh.joinPaths(patch_install_output, "setup.dat"), "setup.dat"),
			]
		
		#
		# Add patch readme files if necessary.
		#
		if (this.hasPatchReadMe()):
			readme_html = this.config["Patch"]["ReadMeHTMLOutputFile"]
			readme_txt = this.config["Patch"]["ReadMeTxtOutputFile"]
			readme_txt_filename = this.sh.splitExt(readme_txt)[0]
			readme_txt_file_ext = this.sh.splitExt(readme_txt)[1]
			
			release_cfg["Packaging"] += \
				[
					(RealtimeAppBuilder.ALL_PLATFORMS, this.sh.joinPaths(patch_build_output, "doc", readme_html), readme_html),
					(RealtimeAppBuilder.WINDOWS_ONLY, this.sh.joinPaths(patch_build_output, "doc", readme_txt_filename + "_win32" + readme_txt_file_ext), readme_txt),
					(RealtimeAppBuilder.LINUX_ONLY, this.sh.joinPaths(patch_build_output, "doc", readme_txt_filename + "_posix"), readme_txt_filename),
				]
				
		RealtimeAppBuilder.RealtimeAppBuilder.initRelease(this)
	
	#---------------------------------------------------------------------------#
	# Initialize the "Consoles" configuration option.
	def initConsoles(this):
		
		if (not this.config.has_key("Consoles")):
			return
		
		console_cfg = this.config["Consoles"]
		
		#
		# ConsolesIncluded
		#
		if (not console_cfg.has_key("ConsolesIncluded")):
			console_cfg["ConsolesIncluded"] = []
			
		if (not type(console_cfg["ConsolesIncluded"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(console_cfg["ConsolesIncluded"]) + "\" is not a "
					"valid list of console file names in the \"ConsolesIncluded\" key "
					"of the \"Consoles\" configuration option. A list was "
					"expected.")
			
		if (not len(console_cfg["ConsolesIncluded"]) > 0):
			# don't do anything with console if none are included
			this.config.pop("Consoles")
			return
		
		#
		# ConsolesSource
		#
		if (not console_cfg.has_key("ConsolesSource")):
			console_cfg["ConsolesSource"] = this.sh.joinPaths(
					"..",
					"..",
					"..",
					"build",
					"bin")
			
		if (not type(console_cfg["ConsolesSource"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(console_cfg["ConsolesSource"]) + "\" is not a "
				"valid path name for the \"ConsolesSource\" key of the "
				"\"Consoles\" configuration option. A string was expected.")	
		
		#
		# ConsolesTarget
		#
		if (not console_cfg.has_key("ConsolesTarget")):
			console_cfg["ConsolesTarget"] = this.sh.joinPaths(
					"${postilion.dir}",
					this.config["Patch"]["AppDirectory"],
					"bin")

		if (not type(console_cfg["ConsolesTarget"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(console_cfg["ConsolesTarget"]) + "\" is not a "
				"valid path name for the \"ConsolesTarget\" key of the "
				"\"Consoles\" configuration option. A string was expected.")	
	
		#
		# IncludeHelpFile
		#
		if (not console_cfg.has_key("IncludeHelpFile")):
			console_cfg["IncludeHelpFile"] = True
			
		if (not type(console_cfg["IncludeHelpFile"]) is types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(console_cfg["IncludeHelpFile"]) + "\" is not "
				"a valid value for the \"IncludeHelpFile\" key of the "
				"\"Console\" configuration option. A boolean was expected.")
		
		#
		# IncludeExeFile
		#
		if (not console_cfg.has_key("IncludeExeFile")):
			console_cfg["IncludeExeFile"] = True
			
		if (not type(console_cfg["IncludeExeFile"]) is types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(console_cfg["IncludeExeFile"]) + "\" is not "
				"a valid value for the \"IncludeExeFile\" key of the "
				"\"Console\" configuration option. A boolean was expected.")
		
		#
		# Run through the consoles in our list and add the .hlp and .exe to the
		# "Content" configuration option
		#
		console_list = console_cfg["ConsolesIncluded"]
		for console_name in console_list:
		
		
			if (console_cfg["IncludeHelpFile"]):
				# include console help file in the "Content" configuration option
				if (os.path.exists(this.sh.joinPaths(
									console_cfg["ConsolesSource"],
									console_name+".hlp"))):
					this.includeFiles(
						[
							(
								"INSTALL",
								"Console "+console_name+" help file",
								this.sh.joinPaths(
									console_cfg["ConsolesSource"],
									console_name+".hlp"),
								this.sh.joinPaths(
									console_cfg["ConsolesTarget"],
									console_name+".hlp"),
							)
						])
				if (os.path.exists(this.sh.joinPaths(
									console_cfg["ConsolesSource"],
									console_name+".chm"))):
					this.includeFiles(
						[
							(
								"INSTALL",
								"Console "+console_name+" help file",
								this.sh.joinPaths(
									console_cfg["ConsolesSource"],
									console_name+".chm"),
								this.sh.joinPaths(
									console_cfg["ConsolesTarget"],
									console_name+".chm"),
							)
						])
					
			if (console_cfg["IncludeExeFile"]):
				# include console exe file in the "Content" configuration option
				this.includeFiles(
					[
						(
							"INSTALL",
							"Console "+console_name+" executable file",
							this.sh.joinPaths(
								console_cfg["ConsolesSource"],
								console_name+".exe"),
							this.sh.joinPaths(
								console_cfg["ConsolesTarget"],
								console_name+".exe"),
						)
					])	
					
	#---------------------------------------------------------------------------#
	# Initialize the "Documentation" configuration option.
	def initPatchDocumentation(this):
		
		if (not this.config.has_key("PatchDocumentation")):
			return
		
		doc_cfg = this.config["PatchDocumentation"]
		
		#
		# DocsIncluded
		#
		if (not doc_cfg.has_key("DocsIncluded")):
			doc_cfg["DocsIncluded"] = []
			
		if (not type(doc_cfg["DocsIncluded"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(doc_cfg["DocsIncluded"]) + "\" is not a "
					"valid list of event names in the \"DocsIncluded\" key "
					"of the \"PatchDocumentation\" configuration option. A list was "
					"expected.")
			
		if (not len(doc_cfg["DocsIncluded"]) > 0):
			# don't do anything with console if none are included
			this.config.pop("PatchDocumentation")
			return
		
		#
		# DocsSource
		#
		if (not doc_cfg.has_key("DocsSource")):
			doc_cfg["DocsSource"] = this.sh.joinPaths(
					"..",
					"..",
					"..",
					"build",
					"doc")
					
		if (not type(doc_cfg["DocsSource"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(doc_cfg["DocsSource"]) + "\" is not a "
				"valid path name for the \"DocsSource\" key of the "
				"\"PatchDocumentation\" configuration option. A string was expected.")

		#
		# DocsTarget
		#
		if (not doc_cfg.has_key("DocsTarget")):
			doc_cfg["DocsTarget"] = this.sh.joinPaths(
					"${postilion.dir}",
					this.config["Patch"]["AppDirectory"],
					"doc")
		
		if (not type(doc_cfg["DocsTarget"]) is types.StringType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(doc_cfg["DocsTarget"]) + "\" is not a "
				"valid path name for the \"DocsTarget\" key of the "
				"\"PatchDocumentation\" configuration option. A string was expected.")
		
		#
		# Run through the documentation in our list and add the file to the
		# "Content" configuration option
		#
		console_list = doc_cfg["DocsIncluded"]
		for doc_file_name in console_list:
		
			# include documentation file in the "Content" configuration option
			this.includeFiles(
				[
					(
						"INSTALL",
						"Documentation "+doc_file_name+" file",
						this.sh.joinPaths(
							doc_cfg["DocsSource"],
							doc_file_name),
						this.sh.joinPaths(
							doc_cfg["DocsTarget"],
							doc_file_name),
					)
				])
	
	#---------------------------------------------------------------------------#
	# Initialize the "Events" configuration option.
	def initEvents(this):
		
		if (not this.config.has_key("Events")):
			return
		
		events_cfg = this.config["Events"]
		
		#
		# EventsIncluded (1)
		#
		if (not events_cfg.has_key("EventsIncluded")):
			events_cfg["EventsIncluded"] = []
			
		if (not type(events_cfg["EventsIncluded"]) is types.ListType):
			raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(events_cfg["EventsIncluded"]) + "\" is not a "
					"valid list of event names in the \"EventsIncluded\" key "
					"of the \"Events\" configuration option. A list was "
					"expected.")
			
		if (not len(events_cfg["EventsIncluded"]) > 0):
			# don't do anything with events if none are included
			this.config.pop("Events")
			return
		
		if (not this.config["Patch"].has_key("DatabaseScriptsSource")):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Patch",
				"DatabaseScriptsSource")
		
		#
		# EventsPackage & EventsIncluded (2)
		#
		if (not events_cfg.has_key("EventsPackage")):
			if (not this.config["Patch"].has_key("JavaBasePackage")):
				raise RealtimeAppBuilderExceptions.ConfigKeyMissing(
					"Events",
					"EventsPackage")
			else:
				events_cfg["EventsPackage"] = this.config["Patch"]["JavaBasePackage"] + ".eventrecorder"
				
		events_package = events_cfg["EventsPackage"]
		included_class_files = []
		
		for event_name in events_cfg["EventsIncluded"]:
			if (not type(event_name) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(event_name) + "\" is not a valid event name in "
					"the \"EventsIncluded\" key of the \"Events\" "
					"configuration option. A string was expected.")
				
			included_class_files.append(
				("INSTALL", "%s.events.%s" % (events_package, event_name)))
				
		# include event class files in the "Content" configuration option
		this.includeClassFiles(included_class_files)
		
		#
		# IncludeDescriptionFiles
		#
		if (not events_cfg.has_key("IncludeDescriptionFiles")):
			events_cfg["IncludeDescriptionFiles"] = True
			
		if (not type(events_cfg["IncludeDescriptionFiles"]) is types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(events_cfg["IncludeDescriptionFiles"]) + "\" is not "
				"a valid value for the \"IncludeDescriptionFiles\" key of the "
				"\"Events\" configuration option. A boolean was expected.")
			
		if (events_cfg["IncludeDescriptionFiles"]):
			package_path = this.sh.packageToPath(events_package)
			
			# include event description file(s) in the "Content" configuration
			# option
			source_dir = this.sh.joinPaths(
				this.config["Patch"]["ClassFileSource"],
				package_path,
				"events",
				"EventDescriptions*.properties")
			
			# the description files will be copied to the build directory during
			# 'buildEvents'
			target_dir = this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"classes",
				package_path,
				"events")
			
			descr_files = [
					(
						"INSTALL",
						"Event descriptions file",
						this.sh.joinPaths(
							target_dir,
							this.sh.splitPath(descr_file)[1]),
						this.sh.joinPaths(
							"${postilion.dir}",
							this.config["Patch"]["AppDirectory"],
							"java",
							"classes",
							package_path,
							"events",
							this.sh.splitPath(descr_file)[1]),
					)
					for descr_file in glob.glob(source_dir)
				]
			
			this.includeFiles(descr_files)
				
		#
		# IncludeMessagesDll & MessagesDllPath
		#
		if (not events_cfg.has_key("IncludeMessagesDll")):
			events_cfg["IncludeMessagesDll"] = True
			
		if (not type(events_cfg["IncludeMessagesDll"]) is types.BooleanType):
			raise RealtimeAppBuilderExceptions.ConfigError(
				"\"" + str(events_cfg["IncludeMessagesDll"]) + "\" is not a "
				"valid value for the \"IncludeMessagesDll\" key of the "
				"\"Events\" configuration option. A boolean was expected.")
			
		if (events_cfg["IncludeMessagesDll"]):
			if (not events_cfg.has_key("MessagesDllPath")):
				events_cfg["MessagesDllPath"] = "..\\..\\..\\build\\bin"
				
			if (not type(events_cfg["MessagesDllPath"]) is types.StringType):
				raise RealtimeAppBuilderExceptions.ConfigError(
					"\"" + str(events_cfg["MessagesDllPath"]) + "\" is not a "
					"valid path name for the \"MessagesDllPath\" key of the "
					"\"Events\" configuration option. A string was expected.")
				
			# include messages.dll file from the build directory into the
			# "Content" configuration option (the messages.dll file will be
			# copied to the build directory during 'buildEvents')
			this.includeFiles(
				[
					(
						"INSTALL",
						"Windows EventLog messages library",
						this.sh.joinPaths(
							this.config["BuildEnvironment"]["OutputDir"],
							"bin",
							"messages.dll"),
						this.sh.joinPaths(
							"${postilion.dir}",
							this.config["Patch"]["AppDirectory"],
							"bin", 
							"messages.dll"),
					)
				],
#				conditions=[("${is.windows}", "EXPRESSION_TRUE")]) # TODO: reinstate once we can do platform-specific validation
				conditions=[])
				
		# ensure that the directory where the support events SQL script gets
		# generated is included in the "SourceDirs" option for the "realtime"
		# data source, and ensure that the file generated in the "collated"
		# directory is included in the "Content" configuration option
		this.includeDataSourceDirs(
			"realtime",
			[(this.getAutoGeneratedSqlDirectory("realtime"),
			RealtimeAppBuilder.INCLUDE_NO_RECURSE)],
			"the support events build directory")
		this.includeSqlFiles(
			"realtime",
			[(this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"sql",
				"collated",
				"dbscript_realtime_data_upgrade.*"),)])
		
	#===========================================================================#
	# Build targets																				 #
	#===========================================================================#

	# All methods which are called to build a section of the application should
	# be placed here.
	#
	# Methods in this section should start with the prefix 'build'. Utility methods
	# that support a particular build target should live in the previous section.
	# This makes it easy to quickly verify that we're checking our target built
	# status for every target.
	
	#---------------------------------------------------------------------------#
	# This method builds the specified target. This method should return True if 
	# a valid build target was specified.
	def buildProjectTarget(this, build_target=None):
		
		if (build_target is None):
			this.buildEntireProject()
		elif (build_target == "all"):
			this.buildEntireProject()
		elif (build_target == "doc"):
			this.buildDocumentation()
			this.generateWikiText()
		elif (build_target == "install"):		
			this.buildInstall()
		elif (build_target == "patch_class"):
			this.generatePatchClass()
			this.buildPatchClass()
		elif (build_target == "release"):
			this.buildRelease()
			this.copyPatchDistributables()
		elif (build_target == "sql"):
			this.generateIncludedSql()
			this.buildEvents()
			this.buildDatabaseScripts()
		elif (build_target == "summary"):
			this.buildSummaryFile()
		elif (build_target == "uninstall"):		
			this.buildUninstall()
		else:
			return False
			
		return True

	#---------------------------------------------------------------------------#
	# Returns a map of project targets (values are descriptions).
	def getProjectTargets(this):
		
		return \
			{
				"all"				:	"Builds the entire patch.",
				"doc"				:	"Builds the patch documentation.",
				"install"		:	"Builds the patch install.",
				#TODO: p4 script
				"patch_class"	:	"Builds the automatically generated patch class.",
				"release"		:	"Builds and packages the patch distributables.",
				"sql"				:	"Builds the SQL scripts (all platforms).",
				"summary"		:	"Builds the patch summary file.",
				"uninstall"		:	"Builds the patch uninstall.",
				"dependencies"	:	"Displays the patch dependencies.",
				"impacts"		:	"Lists all objects that this patch impacts, including classes, stored procs, tables etc.",
				"buildfile"		:  "Creates a new build file with all previous patch dependencies included.",
			}
			
	#---------------------------------------------------------------------------#
	# Builds all targets, except the install, uninstall and release targets,
	# which are done by packageAllTargets().
	def buildEntireProject(this):
		this.buildAllTargets()
		this.packageAllTargets()
		this.copyPatchDistributables()
		
	#---------------------------------------------------------------------------#
	# Builds all the project targets.
	def buildAllTargets(this):
		this.generateIncludedSql()
		this.buildEvents()
		this.buildDatabaseScripts()
		this.generatePatchClass()
		this.buildPatchClass()
		this.buildDocumentation()
		this.buildSummaryFile()
		this.generateWikiText()
		this.generateSubmitScript()
		
	#---------------------------------------------------------------------------#
	# Packages the project by building the project install, uninstall and
	# release targets.
	def packageAllTargets(this):
		this.buildUninstall()
		this.buildInstall()
		this.buildRelease()

	#---------------------------------------------------------------------------#
	# Builds the patch documentation.	
	def buildDocumentation(this):
				
		if (this.hasBuildTargetCompleted("buildPatchDocumentation")):
			return
		
		#
		# Call out to RealtimeAppBuilder to build the documentation. Note that
		# if the "ReadMeFileType" key of the "Patch" configuration option is
		# "CUSTOM" or "NONE", then the initialization phase will ensure that
		# the "Documentation" configuration option is empty. We call this method
		# always to ensure that the build target banner is consistently shown,
		# regardless of the "ReadMeFileType".
		#
		
		RealtimeAppBuilder.RealtimeAppBuilder.buildDocumentation(this)
		
		patch_cfg = this.config["Patch"]
		
		doc_build_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"doc")
		
		#
		# Patch readme
		#
		if (this.hasPatchReadMe()):
		
			readme_html_file = this.sh.joinPaths(
				doc_build_dir, 
				patch_cfg["ReadMeHTMLOutputFile"])
			
			readme_txt_file = this.sh.joinPaths(
				doc_build_dir, 
				patch_cfg["ReadMeTxtOutputFile"])
			
			if (patch_cfg["ReadMeFileType"] == "AUTO"):
				
				#
				# Copy the generated readme to the target output name.
				#
				
				generated_readme_html_file = this.sh.joinPaths(
					doc_build_dir, 
					this.sh.splitPath(patch_cfg["ReadMeHTMLFileTemplate"])[1])
				
				this.sh.copyFile(
					generated_readme_html_file, readme_html_file, critical=1)
								
				#
				# Build the text version of the HTML readme file.
				#

				readme_txt_filename = this.sh.splitExt(readme_txt_file)[0]
				readme_txt_file_ext = this.sh.splitExt(readme_txt_file)[1]

				if (not patch_cfg.has_key("ReadMeTxtFileTemplate")):
					this.sh.log("Converting readme.html to text.")

					readme_txt_file_win32 = \
						readme_txt_filename + "_win32" + readme_txt_file_ext

					# Generate readme.txt by converting from html, using Windows line terminators
					this.convertHtmlToText(
						readme_html_file,
						readme_txt_file_win32,
						False)
					
				else:
					# Generate readme.txt from template
					replacement_strings = patch_cfg["DescriptionFileContent"]["TxtReplacementsMap"]
					#
					# Build the Windows version.
					#
				
					readme_txt_file_win32 = \
						readme_txt_filename + "_win32" + readme_txt_file_ext
					
					this.sh.sedFile(
						patch_cfg["ReadMeTxtFileTemplate"], 
						readme_txt_file_win32,
						replacement_strings)

				#
				# Build the POSIX version by correcting the line terminators.
				#
				
				readme_txt_file_posix = \
					readme_txt_filename + "_posix"
					
				this.sh.convertEOLToPOSIX(
					readme_txt_file_win32,
					readme_txt_file_posix,
					1)
				
			elif (patch_cfg["ReadMeFileType"] == "CUSTOM"):
				
				#
				# Copy the custom HTML readme file to the build folder.
				#
				
				this.sh.copyFile(
					patch_cfg["ReadMeHTMLFile"], readme_html_file+"_temp", critical=1)
				
				#
				# Copy the custom text readme file to the build folder.
				#
					
				this.sh.copyFile(
					patch_cfg["ReadMeTxtFile"], readme_txt_file+"_temp", critical=1)
				
				#
				# Replace the build number at least for custom readme files.
				#
				
				replacement_strings = \
					[
						("__BUILD_NUMBER__", this.config["Project"]["BuildNumber"]),
					]
				
				readme_txt_filename = this.sh.splitExt(readme_txt_file)[0]
				readme_txt_file_ext = this.sh.splitExt(readme_txt_file)[1]
				
				this.sh.sedFile(
					readme_html_file+"_temp", 
					readme_html_file, 
					replacement_strings)
					
				#
				# Build the Windows version.
				#
				
				readme_txt_file_win32 = \
					readme_txt_filename + "_win32" + readme_txt_file_ext
					
				this.sh.sedFile(
					readme_txt_file + "_temp", 
					readme_txt_file_win32, 
					replacement_strings)
				
				#
				# Build the POSIX version by correcting the line terminators.
				#
				
				readme_txt_file_posix = \
					readme_txt_filename + "_posix"
					
				this.sh.convertEOLToPOSIX(
					readme_txt_file_win32, 
					readme_txt_file_posix,
					1)

		this.buildTargetCompleted("buildPatchDocumentation")
	
	#---------------------------------------------------------------------------#
	# Converts an HTML input file to a text representation.
	def convertHtmlToText(this, source, dest, POSIX_EOL=True):
		lynx_cmd = 'lynx.exe -nolist -notitle -nostatus -dump -stderr -dont_wrap_pre '
		lynx_cmd += '-lss="' + this.config["Patch"]["LynxStyleSheet"] + '"'
		lynx_cmd += ' -cfg="' + this.sh.joinPaths(this.getRtfwBinDir(), "lynx.cfg") + '"'
		lynx_cmd += ' "' + source + '" > "' + dest + '_temp"'
		this.sh.runExe(lynx_cmd , critical=1)
		
		if (POSIX_EOL):
			this.sh.convertEOLToPOSIX(
				dest + '_temp',
				dest,
				1)
		else:
			this.sh.convertEOLFromPOSIX(
				dest + '_temp',
				dest,
				1)
	
	#---------------------------------------------------------------------------#
	# Builds the patch information summary file.
	def buildSummaryFile(this):
	
		if (this.hasBuildTargetCompleted("buildSummaryFile")):
			return
			
		this.sh.logHeader("Summary File")
			
		if (len(this.config["AffectedComponents"]) == 0):
			affected_components_txt = "None"
		else:
			affected_components_txt = this.config["AffectedComponents"][0]
			
			for component in this.config["AffectedComponents"][1:]:
				affected_components_txt += "\n" + component
					
		if (len(this.config["AffectedServices"]) == 0):
			affected_services_txt = "None"
		else:
			affected_services_txt = this.config["AffectedServices"][0]
			
			for service in this.config["AffectedServices"][1:]:
				affected_services_txt += "\n" + service
		
		if (len(this.config["Patch"]["PatchesSuperseded"]) == 0):
			patches_superseded_txt = "None"
		else:
			superseded_list = this.config["Patch"]["PatchesSuperseded"]
			patches_superseded_txt = superseded_list[0]
			for patch in superseded_list[1:]:
				patches_superseded_txt += ", " + patch
		
		replacements_strings = \
			[
				("__PATCH_NUMBER__",this.config["Patch"]["Number"]),
				("__BUILD_NUMBER__",this.config["Project"]["BuildNumber"]),
				("__APPLICATION__", this.config["Patch"]["Application"]),
				("__VERSION__", this.config["Patch"]["AppVersion"]),
				("__TITLE__", this.getDescriptionFileSection("TITLE")),
				# Urgency
				("__SYMPTOMS__", this.getDescriptionFileSection("SYMPTOMS")),
				("__CAUSE__", this.getDescriptionFileSection("CAUSE")),
				("__AFFECTED_COMPONENTS__", affected_components_txt),
				("__AFFECTED_SERVICES__", affected_services_txt),
				("__WORKAROUND__", this.getDescriptionFileSection("WORKAROUND")),
				("__SCOPE__", this.getDescriptionFileSection("SCOPE")),
				("__ADDITIONAL_INFORMATION__", this.getDescriptionFileSection("ADDITIONAL_INFO")),
				("__ARCHIVE_NAME__", this.getReleaseArchiveName(None)),
				("__RELEASE_DATE__",	time.strftime ("%d %B %Y", time.localtime (time.time()))),
				("__PATCHES_SUPERSEDED__",	patches_superseded_txt),
			]
		
		# The summary file will always go in the working directory of the patch.
		this.sh.sedFile(
		   this.config["Patch"]["SummaryTemplate"],
			".\\summary.txt",
			replacements_strings)
		
		this.sh.log("Output File : summary.txt")
		
		this.buildTargetCompleted("buildSummaryFile")
			
	#---------------------------------------------------------------------------#

	# Creates a script with perforce commands to submit the patch content
	def generateSubmitScript(this):
		if (this.hasBuildTargetCompleted("generateSubmitScript")):
			return

		this.sh.logHeader("Perforce Submit Script")

		this.sh.makeAllDirs(".\\build\\doc")
		
		f = open(".\\build\\doc\\p4.cmd","w")

		if (this.config["Patch"].has_key("OutputFile")):			
			patch_archive_name = this.config["Patch"]["OutputFile"]
		else:
			patch_archive_name = this.getReleaseArchiveName(None)
		
		if (this.config["Patch"].has_key("OutputDir")):
			patch_distrib_dir = this.config["Patch"]["OutputDir"]
		else:
			patch_distrib_dir = this.sh.joinPaths("..\\..\\distrib", patch_archive_name)

		f.write("p4 add .\\*.*\n")
		f.write("p4 add "+patch_distrib_dir+"\\*.*\n")

		win32_content_dir = this.sh.joinPaths(patch_distrib_dir, "win32")
		unix_content_dir = this.sh.joinPaths(patch_distrib_dir, "unix")

		f.write("p4 add "+win32_content_dir+"\\readme.*\n")
		f.write("p4 add "+unix_content_dir+"\\readme.*\n")

		if (this.config["Patch"]["PatchClassType"] <> "NONE"):
			patch_class_name = this.config["Patch"]["PatchClassName"]
			patch_class_source = this.config["Patch"]["PatchClassSource"]
			patch_java_file = this.sh.joinPaths(
				patch_class_source,
				patch_class_name + ".java")
			f.write("p4 add "+patch_java_file+"\n")
		f.close()	
		
		this.sh.log("Output File : p4.cmd")
		
		this.buildTargetCompleted("generateSubmitScript")

	#---------------------------------------------------------------------------#
	def getPatchName(this, patch_num):
		version = this.config["Patch"]["AppVersion"]
		
		# strip off the v
		version = version[1:]
		
		# strip off the sp version if it is 00
		if (version[-3:] == '.00'):
			version = version[:-3]
		
		return this.config["Patch"]["Application"] + " " + version + " Patch " + patch_num
		
	#---------------------------------------------------------------------------#
	# Generates a wiki.txt file in the build doc folder.
	# This is not copied to the distrib folder
	def generateWikiText(this):
		if (this.hasBuildTargetCompleted("generateWikiText")):
			return
			
		this.sh.logHeader("Wiki File")

		this.sh.makeAllDirs(".\\build\\doc")
		
		if (len(this.config["AffectedComponents"]) == 0):
			affected_components_txt = ""
		else:
			affected_components_txt = this.config["AffectedComponents"][0]
			
			for component in this.config["AffectedComponents"][1:]:
				affected_components_txt += "<br>" + component
					
		if (len(this.config["AffectedServices"]) == 0):
			affected_services_txt = ""
		else:
			affected_services_txt = this.config["AffectedServices"][0]
			
			for service in this.config["AffectedServices"][1:]:
				affected_services_txt += "<br>" + service
		
		if (len(this.config["Patch"]["PatchesSuperseded"]) == 0):
			patches_superseded_txt = ""
		else:
			superseded_list = this.config["Patch"]["PatchesSuperseded"]
			patches_superseded_txt = "[[" + this.getPatchName(superseded_list[0]) + "]]"
			for patch in superseded_list[1:]:
				patches_superseded_txt += "<br>\n"
				patches_superseded_txt += \
					"[[" + this.getPatchName(patch) + "]]"
		
		replacements_strings = \
			this.config["Patch"]["DescriptionFileContent"]["HTMLReplacementsMap"]
		replacements_strings.append(("__PATCHES_SUPERSEDED__",	patches_superseded_txt))
		
		# The wiki markup file will always go to the build doc directory of the patch.
		this.sh.sedFile(
		   this.config["Patch"]["WikiTemplate"],
			".\\build\\doc\\wiki.html",
			replacements_strings)
		
		this.convertHtmlToText(
			".\\build\\doc\\wiki.html",
			".\\build\\doc\\wiki.txt",
			False)
		
		this.sh.log("Output File : wiki.txt")
		
		this.buildTargetCompleted("generateWikiText")

	#---------------------------------------------------------------------------#
	# Builds the patch class.
	def buildPatchClass(this):
	
		if (this.hasBuildTargetCompleted("buildPatchClass")):
			return
		
		patch_cfg = this.config["Patch"]
		
		if (patch_cfg["PatchClassType"] == "NONE"):
			return
		
		# Make sure that the patch class has been generated before we try and
		# compile it.
		
		this.generatePatchClass()
		
		this.sh.logHeader("Build patch class")
				
		patch_class_name = patch_cfg["PatchClassName"]
		patch_class_source = patch_cfg["PatchClassSource"]
		patch_class_package = patch_cfg["PatchClassPackage"]
		
		class_files_source = this.config["Patch"]["ClassFileSource"]
		
		patch_java_file = this.sh.joinPaths(
			patch_class_source,
			patch_class_name + ".java")
		
		# Compile the patch class
		
		classpaths = patch_cfg["BuildClassPaths"]
		
		flags = "-J-client -J-ms128m -J-mx256m -g"
		
		this.sh.log(os.path.abspath(patch_java_file))
		
		this.invokeJavaCompilerOnFile(
			patch_java_file, 
			classpaths, 
			class_files_source, 
			flags)
		
		# Add the patch class file to the content section as a class file to be 
		# installed.
		
		if (not this.config.has_key("Content")):
			this.config["Content"] = []
			
		this.config["Content"].append(
			(
				"ClassFiles", 
				[], # Conditionals
				[
					(
						"INSTALL", 
						patch_class_package + "." + patch_class_name, 
						this.config["Patch"]["ClassFileSource"], 
						this.config["Patch"]["ClassFileTarget"],
					)
				]
			))
		
		this.buildTargetCompleted("buildPatchClass")
		
	#---------------------------------------------------------------------------#
	# Builds the release content.
	def buildRelease(this):
		if (this.hasBuildTargetCompleted("buildPatchRelease")):
			return
			
		this.sh.logBanner(" Packaging patch install")
		
		this.sh.makeAllDirs(
			this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"release"))
		
		content = this.copyPatchContent()
						
		this.packageWindowsInstall(content, None)
		this.packageLinuxInstall(content, None)
		
		this.buildTargetCompleted("buildPatchRelease")
		
	#---------------------------------------------------------------------------#
	# Builds the patch uninstall.
	def buildUninstall(this):

		if (this.hasBuildTargetCompleted("buildUninstall")):
			return
		
		this.sh.logBanner(" Building Patch Uninstall ...")
		
		this.buildInstallScripts()
					
		this.sh.logHeader("Uninstall")
		
		#
		# There is only a single uninstall in the list
		#
			
		uninstall_cfg = this.config["Uninstall"][0]
		
		this.packageUninstallDependencies(uninstall_cfg)
		
		this.packageUninstall(uninstall_cfg)

		uninstall_cfg["BuildOutputDir"] = this.config["BuildEnvironment"]["OutputDir"]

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
	# Builds the patch install.
	def buildInstall(this):

		if (this.hasBuildTargetCompleted("buildInstall")):
			return
		
		this.sh.logBanner(" Building Patch Installation ...")
		
		this.buildInstallScripts()
		this.packageUninstallRollback()
		this.packagePatchesSuperseded()
		
		this.buildInstallJar()
		
		#
		# There is only a single install in the list
		#
		
		install_cfg = this.config["Install"][0]
					
		this.sh.logHeader(install_cfg["Name"] + " Install")
		
		if (install_cfg["CustomJar"] is None):
			this.buildCustomActions(install_cfg)
		
		this.packageInstall(install_cfg)

		install_cfg["Project"] = this.config["Project"]

		install_cfg["BuildOutputDir"] = this.config["BuildEnvironment"]["OutputDir"]

		install_cfg["JDKHome"] = this.config["BuildEnvironment"]["JDKHome"]

		realtime_app_install_builder = this.newRealtimeAppInstallBuilder(
			install_cfg)
		
		realtime_app_install_builder.build()					
			
		this.buildTargetCompleted("buildInstall")
		
	#---------------------------------------------------------------------------#
	# Builds the patch install scripts by packaging the appropriate 
	# configuration options.
	def buildInstallScripts(this):

		if (this.hasBuildTargetCompleted("buildInstallScripts")):
			return
		
		this.packageTemplates()
		this.packageDataSource()
		this.packageDatabase()
		this.packageDependencies()
		this.packageScreensetMain()
		this.packagePatchContent()

		this.buildTargetCompleted("buildInstallScripts")
		
	#---------------------------------------------------------------------------#
	# Builds the events that are automatically included in the patch.
	def buildEvents(this):
		if (this.hasBuildTargetCompleted("buildEvents")):
			return
		
		if (not this.config.has_key("Events")):
			return
		
		this.sh.logBanner(" Building included events")
		
		events_cfg = this.config["Events"]
		
		# Note: We do not explicitly include the event class files here, as
		# these should be handled by the "Content" option as the event class
		# files are included there during 'initEvents'.
		
		# extract support event SQL from application branch into new script
		this.sh.log("Generating SQL upgrade script for %i support events." %\
			len(events_cfg["EventsIncluded"]))
		
		sql_source_file = this.sh.normPath(this.sh.joinPaths(
			this.config["Patch"]["DatabaseScriptsSource"],
			"support_events",
			"support_events_upd_data_upgrade.sql"))
		
		if (not this.sh.exists(sql_source_file)):
			raise RealtimeAppBuilderExceptions.BuildError("Failed to "
				"extract support events SQL from \"%s\": file does not exist."\
				% sql_source_file)
		
		ex = EventRecorderTools.SupportSQLExtractor(sql_source_file)
		
		missing_events = []
		
		output_dir = this.getAutoGeneratedSqlDirectory("realtime")
		this.sh.makeAllDirs(output_dir)
		
		sql_file = open(this.sh.joinPaths(output_dir,
			"support_events_upd_data_upgrade.sql"), "w")
		
		for event_name in events_cfg["EventsIncluded"]:
			event_sql_lines = ex.getSqlForEventName(event_name)
			
			if event_sql_lines is None:
				missing_events.append(event_name)
				continue
			
			sql_file.writelines(event_sql_lines)
			sql_file.write("\n")
			
		sql_file.close()
		
		if (len(missing_events) > 0):
			raise RealtimeAppBuilderExceptions.BuildError("The following "
				"event(s) could not be included in the patch (not found in "
				"\"%s\": %s" % (sql_source_file, ", ".join(missing_events)))
			
		# messages.dll
		if (events_cfg["IncludeMessagesDll"]):
			this.sh.log("Including messages.dll file.")
			
			messages_dll = this.sh.joinPaths(events_cfg["MessagesDllPath"], "messages.dll")
			
			if (not this.sh.exists(messages_dll)):
				raise RealtimeAppBuilderExceptions.BuildError("Failed to "
					"include the messages.dll file: \"%s\" does not exist." %\
					messages_dll)
				
			target_dir = this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"bin")
			
			this.sh.makeAllDirs(target_dir)
			
			this.sh.copyFile(
				messages_dll,
				this.sh.joinPaths(target_dir, "messages.dll"),
				critical=1)
			
			# Note: The file copied above is included in the "Files" section of
			# the "Content" configuration option by the 'initEvents' method.
			
		# EventDescriptions*.properties
		if (events_cfg["IncludeDescriptionFiles"]):
			this.sh.log("Including event description file(s).")
			
			source_dir = this.sh.joinPaths(
				this.config["Patch"]["ClassFileSource"],
				this.sh.packageToPath(events_cfg["EventsPackage"]),
				"events",
				"EventDescriptions*.properties")
			
			descr_files = glob.glob(source_dir)
			
			if (not len(descr_files) > 0):
				raise RealtimeAppBuilderExceptions.BuildError("Failed to "
					"include the \"EventDescriptions*.properties\" file(s): No "
					"such files exist in \"%s\"." % source_dir)
				
			target_dir = this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"classes",
				this.sh.packageToPath(events_cfg["EventsPackage"]),
				"events")
			
			this.sh.makeAllDirs(target_dir)
			
			for file in descr_files:
				this.sh.copyFile(file, target_dir, critical=1)
				
		this.buildTargetCompleted("buildEvents")
		
	#---------------------------------------------------------------------------#
	# This method extracts the necessary SQL source code from the application
	# build directory into files included in this patch.
	def generateIncludedSql(this):
		
		if (this.hasBuildTargetCompleted("generateIncludedSql")):
			return
		
		this.sh.logBanner(" Generating Database scripts for automatically included objects.")
		
		if (this.config["Patch"].has_key("DatabaseScriptsSource")):
			# prepare stored procedure installer scripts
			tsql_files_path = this.sh.joinPaths(
				this.config["Patch"]["DatabaseScriptsSource"],
				"collated",
				"*.tsql")
			tsql_files = glob.glob(tsql_files_path)
			tsql_splitter = SQLSplitter.SQLSplitter(None, tsql_files, None, "tsql")
			tsql_splitter.processFiles()
			tsql_object_groups = tsql_splitter.getObjectGroups()
			
			db2sql_files_path = this.sh.joinPaths(
				this.config["Patch"]["DatabaseScriptsSource"],
				"collated",
				"*.db2sql")
			db2sql_files = glob.glob(db2sql_files_path)
			db2sql_splitter = SQLSplitter.SQLSplitter(None, db2sql_files, None, "db2sql")
			db2sql_splitter.processFiles()
			db2sql_object_groups = db2sql_splitter.getObjectGroups()
			
			## generate stored procedures
			for datasource, datasource_stored_procedures in this.config["StoredProcedures"]:
				datasource_output_dir = this.getAutoGeneratedSqlDirectory(datasource)
				
				tsql_output_objects = {}
				tsql_required_objects = sets.Set()
				
				db2sql_output_objects = {}
				db2sql_required_objects = sets.Set()
				
				this.sh.log("Generating stored procedures for \"%s\" datasource" % datasource)
				
				for proc_name, platform in datasource_stored_procedures:
					# locate the stored procedure definition(s)
					
					# TSQL
					if platform in (RealtimeAppBuilder.ALL_PLATFORMS, RealtimeAppBuilder.DB_PLATFORM_TSQL_ONLY):
						tsql_required_objects.add(proc_name.lower())
						
						for object_defns in tsql_object_groups.itervalues():
							for object_defn in object_defns.itervalues():
								if object_defn["TYPE"] == "PROCEDURE" and object_defn["NAME"].lower() == proc_name.lower():
									object_defn["GROUP"] = "AUTO_GEN_PROCEDURES"
									tsql_output_objects[object_defn["ID"]] = object_defn
									
					tsql_missing_objects = tsql_required_objects - sets.Set([object_defn["NAME"].lower() for object_defn in tsql_output_objects.itervalues()])
					
					if len(tsql_missing_objects) > 0:
						raise RealtimeAppBuilderExceptions.BuildError("Failed "
							"to locate stored procedure(s) in \"%s\": %s" %\
							(tsql_files_path, ", ".join(tsql_missing_objects)))
					
					# DB2
					if platform in (RealtimeAppBuilder.ALL_PLATFORMS, RealtimeAppBuilder.DB_PLATFORM_DB2_ONLY):
						db2sql_required_objects.add(proc_name.lower())
						
						for object_defns in db2sql_object_groups.itervalues():
							for object_defn in object_defns.itervalues():
								if object_defn["TYPE"] == "PROCEDURE" and object_defn["NAME"].lower() == proc_name.lower():
									object_defn["GROUP"] = "AUTO_GEN_PROCEDURES"
									db2sql_output_objects[object_defn["ID"]] = object_defn
									
					db2sql_missing_objects = db2sql_required_objects - sets.Set([object_defn["NAME"].lower() for object_defn in db2sql_output_objects.itervalues()])
					
					if len(db2sql_missing_objects) > 0:
						raise RealtimeAppBuilderExceptions.BuildError("Failed "
							"to locate stored procedure(s) in \"%s\": %s" %\
							(db2sql_files_path, ", ".join(db2sql_missing_objects)))
						
				# write the scripts
				if (not this.sh.exists(datasource_output_dir)):
					this.sh.makeAllDirs(datasource_output_dir)
					
				if tsql_output_objects:
					tsql_splitter.datasource = datasource
					tsql_splitter.output_dir = datasource_output_dir
					tsql_splitter.writeScript(datasource, tsql_output_objects, "stored_procs_generated")
					
				if db2sql_output_objects:
					db2sql_splitter.datasource = datasource
					db2sql_splitter.output_dir = datasource_output_dir
					db2sql_splitter.writeScript(datasource, db2sql_output_objects, "stored_procs_generated")
					
			## generate functions
			for datasource, datasource_functions in this.config["DatabaseFunctions"]:
				datasource_output_dir = this.getAutoGeneratedSqlDirectory(datasource)
				
				tsql_output_objects = {}
				tsql_required_objects = sets.Set()
				
				db2sql_output_objects = {}
				db2sql_required_objects = sets.Set()
				
				this.sh.log("Generating functions for \"%s\" datasource" % datasource)
				
				for func_name, platform in datasource_functions:
					# locate the function definition(s)
					
					# TSQL
					if platform in (RealtimeAppBuilder.ALL_PLATFORMS, RealtimeAppBuilder.DB_PLATFORM_TSQL_ONLY):
						tsql_required_objects.add(func_name.lower())
						
						for object_defns in tsql_object_groups.itervalues():
							for object_defn in object_defns.itervalues():
								if object_defn["TYPE"] == "FUNCTION" and object_defn["NAME"].lower() == func_name.lower():
									object_defn["GROUP"] = "AUTO_GEN_FUNCTIONS"
									tsql_output_objects[object_defn["ID"]] = object_defn
									
					tsql_missing_objects = tsql_required_objects - sets.Set([object_defn["NAME"].lower() for object_defn in tsql_output_objects.itervalues()])
					
					if len(tsql_missing_objects) > 0:
						raise RealtimeAppBuilderExceptions.BuildError("Failed "
							"to locate function(s) in \"%s\": %s" %\
							(tsql_files_path, ", ".join(tsql_missing_objects)))
					
					# DB2
					if platform in (RealtimeAppBuilder.ALL_PLATFORMS, RealtimeAppBuilder.DB_PLATFORM_DB2_ONLY):
						db2sql_required_objects.add(func_name.lower())
						
						for object_defns in db2sql_object_groups.itervalues():
							for object_defn in object_defns.itervalues():
								if object_defn["TYPE"] == "FUNCTION" and object_defn["NAME"].lower() == func_name.lower():
									object_defn["GROUP"] = "AUTO_GEN_FUNCTIONS"
									db2sql_output_objects[object_defn["ID"]] = object_defn
									
					db2sql_missing_objects = db2sql_required_objects - sets.Set([object_defn["NAME"].lower() for object_defn in db2sql_output_objects.itervalues()])
					
					if len(db2sql_missing_objects) > 0:
						raise RealtimeAppBuilderExceptions.BuildError("Failed "
							"to locate function(s) in \"%s\": %s" %\
							(db2sql_files_path, ", ".join(db2sql_missing_objects)))
						
				# write the scripts
				if (not this.sh.exists(datasource_output_dir)):
					this.sh.makeAllDirs(datasource_output_dir)
					
				if tsql_output_objects:
					tsql_splitter.datasource = datasource
					tsql_splitter.output_dir = datasource_output_dir
					tsql_splitter.writeScript(datasource, tsql_output_objects, "functions_generated")
					
				if db2sql_output_objects:
					db2sql_splitter.datasource = datasource
					db2sql_splitter.output_dir = datasource_output_dir
					db2sql_splitter.writeScript(datasource, db2sql_output_objects, "functions_generated")
					
		this.buildTargetCompleted("generateIncludedSql")
		
	#===========================================================================#
	# Packaging methods																			 #
	#===========================================================================#
	
	#---------------------------------------------------------------------------#
	# Packages the "Content" configuration option.
	def packagePatchContent(this):
		
		if (not this.config.has_key("Content")):
			return
		
		packaging_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "packaging")
		content_file = this.sh.joinPaths(packaging_dir, "install_patch_content.xml")
		backup_file = this.sh.joinPaths(packaging_dir, "backup_patch_content.xml")
		uninstall_file = this.sh.joinPaths(packaging_dir, "uninstall_patch_content.xml")
		
		if (not this.sh.exists(packaging_dir)):
			this.sh.makeAllDirs(packaging_dir)
			
		install_writer = RealtimeAppBuilder.InstallWriter(content_file)
		backup_writer = RealtimeAppBuilder.InstallWriter(backup_file)
		uninstall_writer = RealtimeAppBuilder.InstallWriter(uninstall_file)
		
		RealtimeAppBuilder.RealtimeAppBuilder.packageContent(
			this,
			this.config["Content"], 
			install_writer, 
			backup_writer,
			uninstall_writer)
		
		install_writer.close()
		backup_writer.close()	
		uninstall_writer.close()
	
	#---------------------------------------------------------------------------#
	# Packages the patch data source content.
	def packageDataSource(this):
		
		if (len(this.config["Patch"]["AffectedDataSources"]) > 0):
		
			packaging_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "packaging")
			
			init_file = this.sh.joinPaths(packaging_dir, "init_datasources.xml")
			finalize_file = this.sh.joinPaths(packaging_dir, "finalize_datasource_config.xml")
		
			init_writer = RealtimeAppBuilder.InstallWriter(init_file)
			finalize_writer = RealtimeAppBuilder.InstallWriter(finalize_file)
			
			# Only initialize data source properties if this is a server install
			# of the target application.
			init_writer.beginActionSet("${is.server}")
			finalize_writer.beginActionSet("${is.server}")
			
			for datasource in this.config["Patch"]["AffectedDataSources"]:
			
				init_writer.defineDataSource(datasource)
				
				finalize_writer.write("<property "
					"name=\"datasource."+datasource+".platform\" "
					"refid=\"datasource."+datasource+"\" attribute=\"type\" />")
				
				finalize_writer.write("<property name=\""+datasource+".database.name\" attribute=\"database\" refid=\"datasource."+datasource+"\" />")
				finalize_writer.write("<property name=\""+datasource+".schema.name\" attribute=\"schema\" refid=\"datasource."+datasource+"\" />")
				
				finalize_writer.write("<condition property=\"is."+datasource+".sqlserver\" else=\"false\">")
				finalize_writer.write("	<equals value1=\"${datasource."+datasource+".platform}\" value2=\"sqlserver\" />")
				finalize_writer.write("</condition>")
				
				finalize_writer.write("<condition property=\"is."+datasource+".db2luw\" else=\"false\">")
				finalize_writer.write("	<equals value1=\"${datasource."+datasource+".platform}\" value2=\"db2luw\" />")
				finalize_writer.write("</condition>")
			
			init_writer.endActionSet()
			finalize_writer.endActionSet()
					
			init_writer.close()
			finalize_writer.close()
			
	#---------------------------------------------------------------------------#
	# Packages the "Database" configuration option.
	def packageDatabase(this):
	
		if (not this.config.has_key("Database")):
			return
			
		packaging_dir = this.sh.joinPaths(this.config["BuildEnvironment"]["OutputDir"], "packaging")
		
		initialize_install_file = this.sh.joinPaths(packaging_dir, "initialize_database_install.xml")	
		finalize_install_file = this.sh.joinPaths(packaging_dir, "finalize_database_install.xml")
		
		initialize_rollback_file = this.sh.joinPaths(packaging_dir, "initialize_database_rollback.xml")
		rollback_file = this.sh.joinPaths(packaging_dir, "rollback_database.xml")
		finalize_rollback_file = this.sh.joinPaths(packaging_dir, "finalize_database_rollback.xml")
		
		initialize_writer = RealtimeAppBuilder.InstallWriter(initialize_install_file)
		finalize_writer = RealtimeAppBuilder.InstallWriter(finalize_install_file)
		
		initialize_rollback_writer = RealtimeAppBuilder.InstallWriter(initialize_rollback_file)
		rollback_writer = RealtimeAppBuilder.InstallWriter(rollback_file)
		finalize_rollback_writer = RealtimeAppBuilder.InstallWriter(finalize_rollback_file)
		
		initialize_writer.beginActionSet("${is.principal.server}")
		finalize_writer.beginActionSet("${is.principal.server}")
		
		initialize_rollback_writer.beginActionSet("${is.principal.server}")
		rollback_writer.beginActionSet("${is.principal.server}")
		finalize_rollback_writer.beginActionSet("${is.principal.server}")
		
		for datasource in this.config["Patch"]["AffectedDataSources"]:
			
			db_cfg = this.getDatabaseConfiguration(datasource)
			
			initialize_writer.setProperty(
				"rollback.object.group."+datasource, 
				db_cfg["RollbackObjectGroup"])
							
			initialize_writer.beginDatabaseRegistryInstall(
				this.config["Project"]["Name"],
				this.config["Project"]["Version"],
				None,
				datasource)
			
			# TODO: Make changes in the Java to allow for caching of database
			# registry action handlers.
			# 
			# The caching isn't really needed since we already make a new instance
			# of DatabaseRegistryHelper per datasource and there is no need
			# to interleave different installs to the *same* datasource.
			
			finalize_writer.endDatabaseRegistryInstall(datasource)

			# Make sure that we have a default configuration for rollback
			# objects for all affected datasources.
			database_rollback_objects = \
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

			for entry in this.config["Database"]:
				if (entry[0] == datasource):
					database_rollback_objects = entry[1]["RollbackObjects"]
					break
					
			initialize_rollback_writer.setProperty(
				"rollback.object.group."+datasource, 
				db_cfg["RollbackObjectGroup"])
					
			initialize_rollback_writer.beginDatabaseRegistryRollback(
				this.config["Project"]["Name"],
				this.config["Project"]["Version"],
				None,
				datasource)
						
			if (type(database_rollback_objects) is str):
				rollback_writer.importFile(
					database_rollback_objects)
			else:
				this.packageDatabaseRollbackContent(
					database_rollback_objects, 
					rollback_writer, 
					datasource)
			

			# On rollbacks, drop the rollback tables for this patch.
			rollback_writer.dropRollbackTable(
				"${rollback.object.group."+datasource+"}",
				datasource)
				
			rollback_writer.dropRollbackProcedure(
				"${rollback.object.group."+datasource+"}",
				datasource)
				
			rollback_writer.dropRollbackFunction(
				"${rollback.object.group."+datasource+"}",
				datasource)
				
			finalize_rollback_writer.endDatabaseRegistryRollback(datasource)
							
		initialize_writer.endActionSet()
		finalize_writer.endActionSet()
		
		initialize_rollback_writer.endActionSet()
		rollback_writer.endActionSet()
		finalize_rollback_writer.endActionSet()
		
		initialize_writer.close()
		finalize_writer.close()
		
		initialize_rollback_writer.close()
		rollback_writer.close()
		finalize_rollback_writer.close()
		
	#---------------------------------------------------------------------------#
	# Packages the patch uninstall dependencies configuration.
	def packageUninstallDependencies(this, uninstall_cfg):
		
		if ((not uninstall_cfg.has_key("Dependencies")) or 
			 (len(uninstall_cfg["Dependencies"])==0)):
			return
		
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		this.sh.makeAllDirs(output_dir)
		
		writer = RealtimeAppBuilder.InstallWriter(
			this.sh.joinPaths(output_dir, "check_uninstall_dependencies.xml"))
		
		dependencies_cfg = uninstall_cfg["Dependencies"]
		
		this.packageDependenciesConfig(dependencies_cfg, writer, "${target.application.name}")

		writer.close()
			
	#---------------------------------------------------------------------------#
	# Packages the "Install" configuration option.
	def packageInstall(this, config_install):
	
		output_dir = this.sh.joinPaths(
			config_install["OutputDir"],
			"packaging")
			
		this.sh.makeAllDirs(output_dir)
		this.sh.delFiles(this.sh.joinPaths(output_dir,"*.*"))
			
		template_dir = this.sh.joinPaths(
			this.config["Patch"]["TemplateDir"],
			"installfw")
			
		file_list = [
			"realtimeapp_patch.xml"
			]
						
		extensions = config_install["Extensions"]
		
		if (not extensions.has_key("install_content")):
			file_list.append("install_content.xml")
		
		if (not extensions.has_key("backup_content")):
			file_list.append("backup_content.xml")
		
		if (not extensions.has_key("uninstall_content")):
			file_list.append("uninstall_content.xml")
		
		this.packageCustomActions(config_install)
		
		file_replacements = this.processExtensions(extensions, output_dir)
				
		file_replacements.append(
			("__APPLICATION_NAME__", this.config["Patch"]["Application"]))
		file_replacements.append(
			("__APPLICATION_VERSION__", this.config["Patch"]["AppVersion"]))
		file_replacements.append(
			("__PATCH_NUMBER__", this.config["Patch"]["Number"]))
		
		for base_filename in file_list:
			source = this.sh.joinPaths(template_dir, base_filename)
			dest = this.sh.joinPaths(output_dir, base_filename)
			this.sh.sedFile(source, dest, file_replacements)
	
	#---------------------------------------------------------------------------#
	# Packages the "Uninstall" configuration option.
	def packageUninstall(this, config_uninstall):
	
		output_dir = this.sh.joinPaths(
			config_uninstall["OutputDir"],
			"packaging")
			
		this.sh.makeAllDirs(output_dir)
		this.sh.delFiles(this.sh.joinPaths(output_dir,"*.*"))
			
		template_dir = this.sh.joinPaths(
			this.config["Patch"]["TemplateDir"],
			"installfw")
			
		file_list = [
			"realtimeapp_patch_uninstall.xml",
			]
						
		extensions = config_uninstall["Extensions"]
		
		if (not extensions.has_key("uninstall_content")):
			file_list.append("uninstall_content.xml")
		
		this.packageCustomActions(config_uninstall)
		
		file_replacements = this.processExtensions(extensions, output_dir)
		
		file_replacements.append(
			("__APPLICATION_NAME__", this.config["Project"]["Name"]))
		file_replacements.append(
			("__APPLICATION_VERSION__", this.config["Patch"]["AppVersion"]))
		file_replacements.append(
			("__PATCH_NUMBER__", this.config["Patch"]["Number"]))
		
		for base_filename in file_list:
			source = this.sh.joinPaths(template_dir, base_filename)
			dest = this.sh.joinPaths(output_dir, base_filename)
			this.sh.sedFile(source, dest, file_replacements)
		
	#---------------------------------------------------------------------------#
	# Processes a patch extension point section.
	def processExtensions(this, extensions, output_dir):
	
		packaging_rel_dir = this.sh.joinPaths("..","..","..","packaging")
		uninstall_pkg_rel_dir = this.sh.joinPaths("..","..","packaging")
		
		extensions_dict = {
			"__INIT_DATASOURCES__"								: this.sh.joinPaths(packaging_rel_dir, "init_datasources.xml"),
			"__INIT_DATASOURCES_UNINSTALL__"					: this.sh.joinPaths(uninstall_pkg_rel_dir, "init_datasources.xml"),
			"__BACKUP_CONTENT__"									: this.sh.joinPaths("backup_content.xml"),
			"__BACKUP_PATCH_CONTENT__"							: this.sh.joinPaths(packaging_rel_dir,"backup_patch_content.xml"),
			"__CHECK_DEPENDENCIES__"							: this.sh.joinPaths(packaging_rel_dir,"check_dependencies.xml"),
			"__CHECK_UNINSTALL_DEPENDENCIES__"				: this.sh.joinPaths(uninstall_pkg_rel_dir,"check_uninstall_dependencies.xml"),
			"__INITIALIZE_BACKUP__"								: this.sh.joinPaths(packaging_rel_dir,"initialize_backup.xml"),
			"__INSTALL_CONTENT__"								: this.sh.joinPaths("install_content.xml"),
			"__INSTALL_UNINSTALL__"								: this.sh.joinPaths(packaging_rel_dir,"install_uninstall.xml"),
			"__INITIALIZE_CONTENT__"							: this.sh.joinPaths(packaging_rel_dir,"initialize_content.xml"),
			"__INITIALIZE_UNINSTALL_CONTENT__"				: this.sh.joinPaths(uninstall_pkg_rel_dir,"initialize_uninstall_content.xml"),
			"__INSTALL_PATCH_CONTENT__"						: this.sh.joinPaths(packaging_rel_dir,"install_patch_content.xml"),
			"__INITIALIZE_DATABASE_INSTALL__"				: this.sh.joinPaths(packaging_rel_dir,"initialize_database_install.xml"),
			"__INITIALIZE_DATABASE_ROLLBACK__"				: this.sh.joinPaths(uninstall_pkg_rel_dir,"initialize_database_rollback.xml"),
			"__INITIALIZE_INSTALL__"							: this.sh.joinPaths(packaging_rel_dir, "initialize_install.xml"),
			"__INITIALIZE_UNINSTALL__"							: this.sh.joinPaths(uninstall_pkg_rel_dir,"initialize_uninstall.xml"),
			"__FINALIZE_BACKUP__"								: this.sh.joinPaths(packaging_rel_dir,"finalize_backup.xml"),
			"__FINALIZE_CONFIG__"								: this.sh.joinPaths(packaging_rel_dir,"finalize_config.xml"),
			"__FINALIZE_CONTENT__"								: this.sh.joinPaths(packaging_rel_dir,"finalize_content.xml"),
			"__FINALIZE_UNINSTALL__"							: this.sh.joinPaths(uninstall_pkg_rel_dir,"finalize_uninstall.xml"),
			"__FINALIZE_UNINSTALL_CONTENT__"					: this.sh.joinPaths(uninstall_pkg_rel_dir,"finalize_uninstall_content.xml"),
			"__FINALIZE_DATABASE_INSTALL__"					: this.sh.joinPaths(packaging_rel_dir,"finalize_database_install.xml"),
			"__FINALIZE_DATABASE_ROLLBACK__"					: this.sh.joinPaths(uninstall_pkg_rel_dir,"finalize_database_rollback.xml"),
			"__FINALIZE_DATASOURCE_CONFIG__"					: this.sh.joinPaths(packaging_rel_dir,"finalize_datasource_config.xml"),
			"__FINALIZE_DATASOURCE_CONFIG_UNINSTALL__"	: this.sh.joinPaths(uninstall_pkg_rel_dir,"finalize_datasource_config.xml"),
			"__UNINSTALL_CONTENT__"								: this.sh.joinPaths("uninstall_content.xml"),
			"__UNINSTALL_PATCH_CONTENT__"						: this.sh.joinPaths(uninstall_pkg_rel_dir,"uninstall_patch_content.xml"),
			"__UNINSTALL_APPLICATION_REGISTRY__"			: this.sh.joinPaths(uninstall_pkg_rel_dir,"uninstall_application_registry.xml"),
			"__ROLLBACK_DATABASE__"								: this.sh.joinPaths(uninstall_pkg_rel_dir,"rollback_database.xml"),
			"__SCREENSET_FINAL__"								: this.sh.joinPaths(packaging_rel_dir,"screenset_final.xml"),
			"__SCREENSET_MAIN__"									: this.sh.joinPaths(packaging_rel_dir,"screenset_main.xml"),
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
					install_writer = RealtimeAppBuilder.InstallWriter(content_file)
					this.packageContent(value, install_writer)
					install_writer.close()
					extensions_dict[key_string] = \
						this.sh.relativePath(content_file,output_dir)
		
		return extensions_dict.items()
		
	#---------------------------------------------------------------------------#
	# Packages the actions performed by the patch install to register the
	# patch uninstall and to install the uninstall content appropriately.
	def packageUninstallRollback(this):
	
		packaging_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"], "packaging")
		
		install_uninstall_file = this.sh.joinPaths(
			packaging_dir, "install_uninstall.xml")
		install_uninstall_writer = RealtimeAppBuilder.InstallWriter(
			install_uninstall_file)
					
		
		application_patch_dir = \
			"${application.name}_${application.version}_Patch_${patch.number}"
		
		output_dir = this.config["BuildEnvironment"]["OutputDir"]
		
		register_uninstall_file = this.sh.joinPaths(
			packaging_dir, "register_uninstall.xml")
		register_uninstall_writer = RealtimeAppBuilder.InstallWriter(
			register_uninstall_file)
		register_uninstall_writer.beginApplicationRegistry(
			"${postilion.dir}\\.applications")
				
		# Register the patch uninstall script
		register_uninstall_writer.addPatchUninstallScript(
			"${application.name}",
			"${patch.number}",
			"${application.dir}\\uninstall\\"+application_patch_dir+"\\" +
			"scripts\\uninstall.xml")
		
		# Add custom jar to uninstall classpath
		if ((this.config["Uninstall"][0].has_key("CustomJar")) or (this.config["Uninstall"][0].has_key("CustomActions"))):	
			register_uninstall_writer.addPatchUninstallClasspathEntry(
				"${application.name}",
				"${patch.number}",
				"${application.dir}\\uninstall\\"+application_patch_dir+"\\" +
				"lib\\custom.jar")
				
		register_uninstall_writer.endApplicationRegistry()
		register_uninstall_writer.close()
			
		install_uninstall_writer.installFile(
			this.sh.joinPaths(output_dir,"uninstall","scripts","*"),
			"${application.dir}\\uninstall\\"+application_patch_dir+"\\scripts\\")
		install_uninstall_writer.installFile(
			this.sh.joinPaths(output_dir,"uninstall","lib","*"),
			"${application.dir}\\uninstall\\"+application_patch_dir+"\\lib\\")
		sql_dir = this.sh.joinPaths(output_dir,"uninstall","sql")
		if (this.sh.exists(sql_dir)):
			file_list = find.find("*", sql_dir)
			if	 (len(file_list) > 0):
				install_uninstall_writer.installFile(
					this.sh.joinPaths(output_dir,"uninstall","sql","*"),
					"${application.dir}\\uninstall\\"+application_patch_dir+"\\sql\\")
		
		install_uninstall_writer.close()
	
	#---------------------------------------------------------------------------#
	# Packages the registration of patches superseded by this patch.
	def packagePatchesSuperseded(this):
	
		patch_cfg = this.config["Patch"]
		
		#
		# If this patch does not supersede any other patches then there are no
		# dependencies for this patch to be registered.
		#
		if (len(patch_cfg["PatchesSuperseded"]) == 0):
			return
			
		packaging_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")
		
		register_dependencies_file = this.sh.joinPaths(
			packaging_dir, "register_patch_dependencies.xml")
		
		register_dependencies_writer = RealtimeAppBuilder.InstallWriter(
			register_dependencies_file)
		
		register_dependencies_writer.beginApplicationRegistry(
			"${postilion.dir}\\.applications")
		
		#
		# This patch must list all of the patches that it supersedes in the
		# application registry.
		#
		for superseded_patch in patch_cfg["PatchesSuperseded"]:
		
			register_dependencies_writer.addPatchDependency(
				patch_cfg["Application"],
				patch_cfg["Number"],
				superseded_patch)
				
		register_dependencies_writer.endApplicationRegistry()
		
		register_dependencies_writer.close()
	
	#---------------------------------------------------------------------------#
	# Packages patch install script templates.
	def packageTemplates(this):
	
		output_dir = this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"packaging")

		# Prepare the output directory
		this.getShell().delDir(output_dir)
		this.sh.makeAllDirs(output_dir)
			
		template_dir = this.sh.joinPaths(
			this.config["Patch"]["TemplateDir"],
			"installfw")
		
		file_list = [
			"init_platform.xml",
			"initialize_backup.xml",
			"finalize_install.xml",
			"finalize_uninstall.xml",
			"register_patch.xml",
			"screenset_main.xml",
			"screenset_final.xml",
			"initialize_install.xml",
			"initialize_uninstall.xml",
			"uninstall_application_registry.xml"]

		for base_filename in file_list:
			source = this.sh.joinPaths(template_dir, base_filename)
			dest = this.sh.joinPaths(output_dir, base_filename)
			this.sh.sedFile(
				source,
				dest,
				[
					("__APPLICATION_NAME__", this.config["Patch"]["Application"]),
					("__APPLICATION_DIR__", "${postilion.dir}\\" + this.config["Patch"]["AppDirectory"]),
					("__APPLICATION_VERSION__", this.config["Patch"]["AppVersion"]),
					("__PATCH_NUMBER__", this.config["Patch"]["Number"]),
					("__PATCH_VERSION__", this.config["Project"]["Version"]),
				])
	
	#===========================================================================#
	# Build helper methods																		 #
	#===========================================================================#
	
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
	
		source_dir = this.config["Patch"]["ClassFileSource"]
		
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
	# Copies the content to be included in the patch distributables to the
	# release folder.
	def copyPatchContent(this):
		
		if (this.config["Patch"].has_key("OutputFile")):			
			full_name = this.config["Patch"]["OutputFile"]
		else:
			full_name = this.getReleaseArchiveName(None)
							
		if (this.config["Patch"]["BrandingStyle"] == "up"):
			package_dir = this.sh.joinPaths(
				"Postilion",
				this.config["Patch"]["ReleaseDir"],
				full_name)
		else:
			package_dir = this.sh.joinPaths(
				"S1",
				this.config["Patch"]["ReleaseDir"],
				full_name)
		
		result = \
		{
			"full_name" : full_name,
			"package_dir" : package_dir,
			"content" : [],
		}
		
		for item in this.config["Release"]["Packaging"]:
			file = this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				"release",
				package_dir,
				item[2])
			path = this.sh.splitPath(file)[0]
			this.sh.makeAllDirs(path)
			if this.sh.isDir(item[1]):
				this.sh.copyDir(item[1], file, critical=1)
			else:
				this.sh.copyFile(item[1], file, critical=1)
			
			result["content"].append( (item[0], package_dir+"\\"+item[2]) )
			
		return result
	
	#---------------------------------------------------------------------------#
	# Returns a map of the recognisable description file sections to the name
	# of the key for the ["Patch"]["DescriptionFileContent"] dictionary that
	# contains the contents of the section.
	def getPatchDescriptionFileSections(this):
		return \
			{
				"TITLE" 				: "Title",
				"SYMPTOMS"			: "Symptoms",
				"CAUSE"				: "Cause",
				"WORKAROUND"		: "Workaround",
				"SCOPE"				: "Scope",
				"ADDITIONAL_INFO"	: "AdditionalInformation",
			}
			
	#---------------------------------------------------------------------------#
	# Returns the content of the specified section from the description file.
	# If the content is empty, the value of the default_content parameter will
	# be returned.
	def getDescriptionFileSection(this, section, default_content="None"):
		
		sections = this.getPatchDescriptionFileSections()
		
		# Check if the section is recognisable.
		if (not sections.has_key(section)):
			raise RealtimeAppBuilderExceptions.ConfigError(         
				"\"" + str(section) + "\" is not a recognised description file "
				"section.")

		key = sections[section]
		
		description_file_content = \
			this.config["Patch"]["DescriptionFileContent"]
		
		# If this section was not present in the description file then return
		# the default content specified.
		if (not description_file_content.has_key(key)):
			return default_content
		
		return description_file_content[key]
			
	#---------------------------------------------------------------------------#
	# Returns the name, without the extension, of the distributable archives
	# that will be created from the content in the release folder.
	def getReleaseArchiveName(this, edition):		
	
		project_name = this.config["Release"]["ProjectName"]
		
		# v5.0.00.111673-r5.0: v[0] = v5; v[1] = 0; v[2] = 00; v[3] = 000; v[4] = 12345
		v = string.split(this.config["Release"]["ProjectVersion"],".")
		
		if (v[2][0:2] == "00"):
			if (len(v[2]) == 2):
				service_pack_str = ""
			else:
				service_pack_str = v[2][2:]
		else:
			service_pack_str = ".sp"+v[2]
	
		if (v[3][0:3] == "000"):
			if (len(v[3]) == 3):
				patch_str = ""
			else:
				patch_str = v[3][3:]
		else:
			patch_str = "patch"+v[3]
	
		version = v[0]+'.'+v[1]+service_pack_str+"_"+patch_str+"_build"+v[4]
		
		if edition is None:
			full_name = project_name+"_"+version
		else:
			full_name = project_name+"_"+this.getShortEdition(edition)+"_"+version
			
		full_name = string.replace(full_name, " ", "")
		full_name = string.replace(full_name, "-", "_")
				
		return full_name
			
	#---------------------------------------------------------------------------#
	# Copies the packed distributable patch archives to the specified patch 
	# distributable output directory.
	def copyPatchDistributables(this):
		
		archive_ext = ["exe", "exe.md5.txt", "tar.gz", "tar.gz.md5.txt"]
		
		if (this.config["Patch"].has_key("OutputFile")):			
			patch_archive_name = this.config["Patch"]["OutputFile"]
		else:
			patch_archive_name = this.getReleaseArchiveName(None)
		
		if (this.config["Patch"].has_key("OutputDir")):
			patch_distrib_dir = this.config["Patch"]["OutputDir"]
		else:
			patch_distrib_dir = this.sh.joinPaths("..\\..\\distrib", patch_archive_name)
		
		patch_distrib_dir = this.sh.absPath(patch_distrib_dir)
		
		this.sh.delDir(patch_distrib_dir)
		this.sh.makeAllDirs(patch_distrib_dir)
				
		for ext in archive_ext:
		
			archive_path = this.sh.joinPaths(
				this.config["BuildEnvironment"]["OutputDir"],
				patch_archive_name + "." + ext)
			
			if (this.sh.exists(archive_path)):
				this.sh.copyFile(
					archive_path, 
					this.sh.joinPaths(patch_distrib_dir, patch_archive_name + "." + ext), 
					1)
		
		win32_content_dir = this.sh.joinPaths(patch_distrib_dir, "win32")
		unix_content_dir = this.sh.joinPaths(patch_distrib_dir, "unix")
		
		this.sh.makeAllDirs(win32_content_dir)
		this.sh.makeAllDirs(unix_content_dir)
		
		for item in this.config["Release"]["Packaging"]:
				
			platform = item[0]
			file = item[1]
			
			if (platform == RealtimeAppBuilder.WINDOWS_ONLY):
				content_dirs = [win32_content_dir]
			elif (platform in [RealtimeAppBuilder.LINUX_ONLY, RealtimeAppBuilder.AIX_ONLY]):
				content_dirs = [unix_content_dir]
			elif (platform == RealtimeAppBuilder.ALL_PLATFORMS):
				content_dirs = [win32_content_dir, unix_content_dir]
			
			for content_dir in content_dirs:
				
				file = this.sh.joinPaths(
					content_dir,
					item[2])
				path = this.sh.splitPath(file)[0]
				this.sh.makeAllDirs(path)
				if this.sh.isDir(item[1]):
					this.sh.copyDir(item[1], file, critical=1)
				else:
					this.sh.copyFile(item[1], file, critical=1)
				
		#TODO: Copy manual patch content here.
	
	#---------------------------------------------------------------------------#
	# Validate that a classfile exists in the specified location.
	# This requires case sensitive filename matching and not just asking the OS
	# whether the file exists.
	def checkClassfileExists(this, basedir, classfile):
		sh = this.getShell()
		packages = string.split(classfile, '\\')
		for p in packages[0:-1]:
			if not sh.exists2(basedir, p):
				return False
			basedir = os.path.join(basedir, p)
		
		# Package has been validated, now check the classfile
		c = packages[-1]
		if not sh.exists2(basedir, c):
			return False
		return True
	
	#---------------------------------------------------------------------------#
	# Generates the patch class source Java.
	def generatePatchClass(this):
	
		if (this.hasBuildTargetCompleted("generatePatchClass")):
			return
			
		patch_cfg = this.config["Patch"]
		
		if (patch_cfg["PatchClassType"] == "NONE"):
			return
			
		this.sh.logHeader("Generate patch class")
		
		#
		# Collect the information about the files and class files being installed
		# by this patch then replace the appropriate markers in the patch 
		# template file.
		#
		
		patch_class_name = patch_cfg["PatchClassName"]
		patch_class_source = patch_cfg["PatchClassSource"]
		patch_class_package = patch_cfg["PatchClassPackage"]
		patch_class_template = patch_cfg["PatchClassTemplate"]
		
		class_files_str = ""
		files_str = ""
		
		for tuple in this.config["Content"]:
			content_type = tuple[0]
			
			if (content_type == "Files"):
				operations = tuple[2]
				
				for operation in operations:
					if (operation[0] == "INSTALL"):
						source = operation[2]
						destination = operation[3]
						recurse_flags = operation[5]
							
						file_list = []
						
						# We need to work out the actual absolute destination for 
						# this file on the target machine so that we can validate
						# it correctly.
						# 
						# Installation of files described by a wildcarded source
						# pattern or a source directory is a little complicated.
						# Consider the following example:
						#
						# Source: .\folder\*\*.dll
						# Destination: %POSTILIONDIR%\realtime\folder\
						#
						# This source means that we want to install all DLL files
						# in all direct subdirectories of the directory called
						# "folder".
						#
						# Assume that there are 2 such files:
						#
						# .\folder\bin\a.dll
						# .\folder\etc\b.dll
						#
						# Now, what we need to do is work out where these files
						# will be installed on the target machine. This involves
						# Based on the destination (which, in the case of 
						# wildcarded sources must always be a directory. See
						# initContentFiles(...)) the files should be located
						# at:
						# 
						# %POSTILIONDIR%\realtime\folder\bin\a.dll
						# %POSTILIONDIR%\realtime\folder\etc\b.dll
						#
						# The destination path on the target machine will always
						# be the specified destination directory *plus* the 
						# source path of the file *relative* to the non-wildcarded
						# portition of the source path. So, in the above example:
						#
						# bin\a.dll
						# etc\b.dll
						#
						# Remember that everything (and including) the first 
						# wildcared portition of the source pattern will be installed
						# to the target machine with the same folder structure as on
						# the source machine.
						for entry in glob.glob(source):
							
							# First get the absolute path to the source path. This
							# could be a directory or a file.
							entry = this.sh.absPath(entry)

							# In the case where the source path represents a directory,
							# add a final path separator if it isn't already present.
							# This is to ensure that when we do the splitPath(...)
							# operation below if the entry is a directory then the
							# first element returned will be the entire path and the
							# second element will be empty. This will prevent 
							# unintentional inclusion of files in the same location as
							# the directory itself when we perform the listFiles(...)
							# operation.
							if ((this.sh.isDir(entry)) and (not entry.endswith("\\"))):
								entry = this.sh.joinPaths(entry, "")

							# If the source pattern for the file contains a wildcard
							# character then find the part of the path up to the 
							# position of the wildcard character (non-inclusive).
							if (RealtimeAppBuilder.isWildCarded(source)):
								abs_source = source[0:source.find("*")]
								abs_source = source[0:abs_source.rfind("\\") + 1]
							else:
								abs_source = source

							if (this.sh.isDir(entry)):
								if (recurse_flags == RealtimeAppBuilder.INCLUDE_RECURSE):
									for source_file in this.sh.listFiles(this.sh.splitPath(entry)[0], 1):
										file_list = file_list + [(abs_source, source_file)]
								elif (recurse_flags == RealtimeAppBuilder.INCLUDE_NO_RECURSE):
									for source_file in this.sh.listFiles(this.sh.splitPath(entry)[0], 0):
										file_list = file_list + [(abs_source, source_file)]
							else:
								file_list.append((abs_source, entry))
							
						for (source_dir, file) in file_list:
						
							destination_file = this.sh.splitPath(destination)[1]
				
							if (destination_file == ""):
								destination_file = this.sh.joinPaths(
									destination,
									this.sh.relativePath(file, source_dir))
							else:
								destination_file = destination
							
							# We are building a Java string.						
							destination_file = string.replace(destination_file, "${postilion.dir}", "%POSTILIONDIR%")
							destination_file = string.replace(destination_file, "\\", "\\\\")
							
							# We only perform validation on destination files that
							# do not contain install properties other than 
							# ${postilion.dir}.
							if (RealtimeAppBuilder.containsProperty(destination_file)):
								this.logWarning("The destination file \"" + 
									destination_file + "\" of an install file " +
									"operation contains one or more install " +
									"properties other than ${postilion.dir}. Please " +
									"note that patch validation will NOT be performed " +
									"on these files.")
							else:
								files_str += "\t\tcheckFileDate(\"" + destination_file + "\", \"" + RealtimeAppBuilder.getFileModifiedDate(entry) + "\", patch_status);\n"
							
			if (content_type == "ClassFiles"):
				operations = tuple[2]
				
				for operation in operations:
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
						
						class_location = file[0:(ix - 1)]
						class_file = file[ix:len(file)]
						
						if not this.checkClassfileExists(class_location, class_file):
							raise RealtimeAppBuilderExceptions.ConfigError(
								"The class file \"" + str(class_file) + "\" of an install "
								"class file content operation does not exist in the source "
								"directory \"" + class_location + "\" specified in the "
								"\"ClassFileSource\" configuration option.")
						
						# TODO: Maybe wrap the validation operations in a call to 
						# python methods. This will give people the opportunity to add
						# there own validation methods easily. Also, we will then need
						# to add a call to a custom replacement method before we write out
						# the file.
						
						class_file_path = this.sh.joinPaths(
							target,
							class_file)
														
						# We are building a Java string.						
						class_file_path = string.replace(class_file_path, "${postilion.dir}", "%POSTILIONDIR%")
						class_file_path = string.replace(class_file_path, "\\", "\\\\")
						
						# We only perform validation on destination files that
						# do not contain install properties other than 
						# ${postilion.dir}.
						if (RealtimeAppBuilder.containsProperty(class_file_path)):
							this.logWarning("The class file target\"" + 
								class_file_path + "\" of an install class file " +
								"operation contains one or more install " +
								"properties other than ${postilion.dir}. Please " +
								"note that patch validation will NOT be performed " +
								"on these files.")
						else:
							class_files_str += "\t\tcheckFileDate(\"" + class_file_path + "\", \"" + RealtimeAppBuilder.getFileModifiedDate(file) + "\", patch_status);\n"
		
		# Add the patch class file to the list of class files to be checked 
		# during patch validation.
		
		class_file_path = this.sh.joinPaths(
		 	"%POSTILIONDIR%",
		 	patch_cfg["AppDirectory"],
		 	"java",
		 	"classes",
		 	this.sh.joinPaths(
		 		string.replace(patch_class_package, ".", "\\"), 
		 		patch_class_name) + ".class")
					
		# We are building a Java string.
		class_file_path = string.replace(class_file_path, "\\", "\\\\")
						
		class_files_str += "\t\tcheckFileDate(\"" + class_file_path + \
			"\", \"" + time.strftime("%Y/%m/%d", time.localtime(time.time())) + \
			"\", patch_status);\n"
		
		stored_procedures_str = ""
		
		dbr_patch_version_string = \
			this.config["Project"]["MajorVersion"] + "." + \
			this.config["Project"]["MinorVersion"] + "." + \
			this.config["Project"]["ServicePack"] + "." + \
			this.config["Project"]["Patch"]
			
		for datasource_tuple in this.config["StoredProcedures"]:
			
			datasource = datasource_tuple[0]
			datasource_stored_procedures = datasource_tuple[1]
			
			for stored_procedure_defn in datasource_stored_procedures:
				# only check cross-platform stored procs, since we do not
				# support platform-specific branching operations
				# TODO: add checks for platform-specific stored procedures
				if stored_procedure_defn[1] == RealtimeAppBuilder.ALL_PLATFORMS:
					stored_procedures_str += "\t\tcheckStoredProcedureCreated(\"" + \
						patch_cfg["Application"] + "\", \"" + stored_procedure_defn[0] + \
						"\", \"" + datasource + "\", \"" + dbr_patch_version_string + \
						"\", patch_status);\n"
						
		# TODO: add checks for database functions as with stored procedures above	
		
		# The title of each issue addressed by the patch must appear on a new line. 
		# Insert Java style new lines in the appropriate spot when doing the replacement
		# in the file. The Java SDK will interpret this correctly to ensure that the
		# titles of the patches are correctly displayed.
		title = string.replace(this.getDescriptionFileSection("TITLE"), "\n", "\\n");
		
		replacements = \
			[
				("__PATCH_CLASS_PACKAGE__", patch_class_package),
				("__APPLICATION_NAME__", patch_cfg["Application"]),
				("__APPLICATION_VERSION__", patch_cfg["AppVersion"]),
				("__PATCH_NUMBER__", patch_cfg["Number"]),
				("__PATCH_CLASS_NAME__", patch_class_name),
				("__CLASS_FILE_LIST__", class_files_str),
				("__ARBITRARY_FILE_LIST__", files_str),
				("__STORED_PROCEDURES_CREATED_LIST__", stored_procedures_str),
				("__TITLE__", title),
				("__VERSION_STRING__", this.config["Project"]["Version"]),
			]
		
		patch_java_file = this.sh.joinPaths(
			patch_class_source,
			patch_class_name + ".java")
			
		this.sh.sedFile(
			patch_class_template, 
			patch_java_file, 
			replacements)
		
		this.buildTargetCompleted("generatePatchClass")
		
	#---------------------------------------------------------------------------#
	# Returns the directory where SQL scripts for automatically included objects
	# for the given data source will be generated.
	def getAutoGeneratedSqlDirectory(this, datasource):
		return this.sh.joinPaths(
			this.config["BuildEnvironment"]["OutputDir"],
			"sql",
			"auto_generated",
			datasource)
		
	#---------------------------------------------------------------------------#
	# Includes one or more directories in the "SourceDirs" key of the "Database"
	# config option such that it does not occur more than once.  If an existing
	# entry is found with a different inclusion/exclusion indicator, this method
	# will raise an exception (customize message with the 'dir_name' argument).
	#
	# Note: This method does not detect clashes where a parent directory of a
	# given source directory was included recursively.
	def includeDataSourceDirs(this, datasource, datasource_dirs, dir_name="a build directory"):
		# Ensure that the "Database" configuration option is in a standard
		# format (i.e. not its legacy format), since we will be including the
		# given directory in the "SourceDirs" key of the given data source, an
		# operation which makes more sense on a fixed structure than having to
		# cater for multiple possible structures.
		this.formatDatabase()
		
		# create "Database" config option if it does not exist
		db_cfg = this.config.setdefault("Database", [])
		
		source_dirs = []
		datasource_specified = False
		
		for datasource_details in db_cfg:
			if datasource_details[0] == datasource:
				datasource_specified = True
				source_dirs = datasource_details[1].setdefault("SourceDirs", [])
				
				break
			
		if not datasource_specified:
			# no entry for this data source: create it
			db_cfg.append((datasource, {"SourceDirs": source_dirs}))
			
		already_included = []
		
		for source_dir_spec in source_dirs:
			for datasource_dir in datasource_dirs:
				if this.sh.pathNamesAreEqual(source_dir_spec[0], datasource_dir[0]):
					already_included.append(datasource_dir)
					
					if source_dir_spec[1] != datasource_dir[1]:
						raise RealtimeAppBuilderExceptions.ConfigInvalid("Database",
							"The directory name \"%s\" in the \"SourceDirs\" key "
							"of the \"%s\" data source conflicts with the location "
							"of %s." %\
							(source_dir_spec[0], datasource, dir_name))
						
		source_dirs.extend(
			[dsd for dsd in datasource_dirs if dsd not in already_included])
			
	#---------------------------------------------------------------------------#
	# Includes class files in the "Content" configuration option such that each
	# class file does not occur more than once.
	#
	# Note: This method should be called after the 'initPatchContent' method,
	# but before the 'initPatchContentFinal' method, as it assumes the correct
	# structure of the "Content" configuration option and modifies it.
	def includeClassFiles(this, class_files, conditions=[]):
		# look for an existing matching entry
		already_included = []
		
		for content_section in this.config.setdefault("Content", []):
			if content_section[0] != "ClassFiles":
				continue
			
			current_conditions = content_section[1]
			current_classes = content_section[2]
			
			for operation in current_classes:
				for cf in class_files:
					content_type, class_file = cf
					
					if operation[1] != class_file:
						continue
					
					if operation[0] != content_type:
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
							"Content",
							"The operation for the class file \"%s\" in the "
							"\"Content\" configuration option is \"%s\", but "
							"should be \"%s\"." %\
							(operation[1], operation[0], content_type))
						
					lcc = len(current_conditions)
					
					if len(conditions) == lcc and\
						sum([c in current_conditions for c in conditions]) == lcc:
						already_included.append(cf)
					else:
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
							"Content",
							"The conditional section for the class file \"%s\" "
							"is \"%s\", but should be \"%s\"." %\
							(operation[3], current_conditions, conditions))
						
		# if we reached this point the class file has not been included yet
		class_files_list = [cf for cf in class_files if cf not in already_included]
		
		if len(class_files_list) > 0:
			this.config["Content"].append(
				("ClassFiles", conditions, class_files_list))
		
	#---------------------------------------------------------------------------#
	# Includes SQL files in the "Content" configuration option such that each
	# SQL file does not occur more than once.
	#
	# Note: This method should be called after the 'initPatchContent' method,
	# but before the 'initPatchContentFinal' method, as it assumes the correct
	# structure of the "Content" configuration option and modifies it.
	#
	# Note: This method cannot match a supplied file name that contains wild
	# card characters unless it is identical to an existing entry, i.e. the wild
	# card characters are in the same places.  For example, supplying:
	#  ("FILE", ".\\build\\sql\\collated\\dbscript_realtime_blah.*", ...)
	# will match (the existing):
	#  ("FILE", ".\\build\\sql\\collated\\dbscript_realtime_blah.*", ...)
	# but not (the existing):
	#  ("FILE", ".\\build\\sql\\collated\\dbscript_realtime_blah.tsql", ...)
	# , however supplying:
	#  ("FILE", ".\\build\\sql\\collated\\dbscript_realtime_blah.db2sql", ...)
	# will match (the existing):
	#  ("FILE", ".\\build\\sql\\collated\\dbscript_realtime_blah.*", ...)
	def includeSqlFiles(this, datasource, sql_files, conditions=[]):
		# look for an existing matching entry
		already_included = []
		
		for content_section in this.config.setdefault("Content", []):
			# existing SQL entries can have None as a datasource, in which case
			# we assume it is "realtime"
			if not (content_section[0] == "SQL" and
				((content_section[1] or "realtime") == datasource)):
				continue
			
			current_conditions = content_section[2]
			current_sql = content_section[3]
			
			for operation in current_sql:
				if operation[0] != "FILE":
					continue
				
				for sql_file in sql_files:
					# see note above method declaration for notes on the below
					# comparison
					if not this.sh.pathNamesAreEqual(sql_file[0], operation[1]):
						continue
					
					# use default values of 'platform' and
					# 'partition_info_table' for comparison, if necessary
					if len(sql_file) == 1:
						sql_file += (None,)
					if len(sql_file) == 2:
						sql_file += (None,)
						
					if operation[2] != sql_file[1]:
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
							"Content",
							"The platform for the SQL file \"%s\" in the "
							"\"Content\" configuration option is \"%s\", but "
							"should be \"%s\"." %\
							(operation[1], operation[2], sql_file[1]))
						
					if operation[3] != sql_file[2]:
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
							"Content",
							"The partition info table for the SQL file \"%s\" "
							"in the \"Content\" configuration option is "
							"\"%s\", but should be \"%s\"." %\
							(operation[1], operation[3], sql_file[2]))
						
					lcc = len(current_conditions)
					
					if len(conditions) == lcc and\
						sum([c in current_conditions for c in conditions]) == lcc:
						# already included
						already_included.append(sql_file)
					else:
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
								"Content",
								"The conditional section for the SQL file "
								"\"%s\" is \"%s\", but should be \"%s\"." %\
								(operation[3], current_conditions, conditions))
						
		# if we reached this point the SQL file has not been included yet
		sql_files_list = []
		
		for sql_file in sql_files:
			if len(sql_file) == 1:
				sql_file += (None,)
			if len(sql_file) == 2:
				sql_file += (None,)
				
			if sql_file not in already_included:
				sql_files_list.append(("FILE",) + sql_file)
				
		if len(sql_files_list) > 0:
			this.config["Content"].append(
				("SQL", datasource, conditions, sql_files_list))
			
			# ensure that the affected data source is mentioned in the
			# "Patch" configuration option
			if (datasource not in this.config["Patch"]["AffectedDataSources"]):
				this.config["Patch"]["AffectedDataSources"].append(datasource)
				
	#---------------------------------------------------------------------------#
	# Includes files in the "Content" configuration option such that each does
	# not occur more than once.
	#
	# Note: This method should be called after the 'initPatchContent' method,
	# but before the 'initPatchContentFinal' method, as it assumes the correct
	# structure of the "Content" configuration option and modifies it.
	def includeFiles(this, files, conditions=[]):
		# look for an existing entry that matches on source or destination,
		# and ensure that they are an exact match, otherwise raise an
		# exception noting the conflict
		already_included = []
		
		for content_section in this.config.setdefault("Content", []):
			if content_section[0] != "Files":
				continue
			
			current_conditions = content_section[1]
			current_files = content_section[2]
			
			for operation in current_files:
				for f in files:
					content_type, description, file, destination = f
					
					if not this.sh.pathNamesAreEqual(operation[2], file):
						if this.sh.pathNamesAreEqual(operation[3], destination):
							raise RealtimeAppBuilderExceptions.ConfigInvalid(
								"Content",
								"The file source \"%s\" that is to be "
								"installed to \"%s\" should be \"%s\"." %\
								(operation[2], operation[3], file))
							
						continue
					
					if operation[0] != content_type:
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
							"Content",
							"The operation for the file \"%s\" is \"%s\", but "
							"should be \"%s\"." %\
							(operation[3], operation[0], content_type))
						
					if not this.sh.pathNamesAreEqual(operation[3], destination):
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
							"Content",
							"The destination of the file \"%s\" is \"%s\", but "
							"should be \"%s\"." %\
							(operation[2], operation[3], destination))
						
					lcc = len(current_conditions)
					
					if len(conditions) == lcc and\
						sum([c in current_conditions for c in conditions]) == lcc:
						# already included
						already_included.append(f)
					else:
						raise RealtimeAppBuilderExceptions.ConfigInvalid(
							"Content",
							"The conditional section for the file \"%s\" is "
							"\"%s\", but should be \"%s\"." %\
							(operation[3], current_conditions, conditions))
						
		# if we reached this point the file has not yet been included yet
		files_list = [f for f in files if f not in already_included]
		
		if len(files_list) > 0:
			this.config["Content"].append(("Files", conditions, files_list))
		
	#===========================================================================#
	# General helper methods																	 #
	#===========================================================================#

	#---------------------------------------------------------------------------#
	# Returns a new PostilionVersion instance.
	#
	# This method was overridden from RealtimeAppBuilder to ensure that for
	# for patchs the Realtime Framework version indicator is not required by
	# default.
	def newPostilionVersion(this, str, rtfw_ver_reqd=False):
		return RealtimeAppBuilder.PostilionVersion(str, False)
	
	#---------------------------------------------------------------------------#
	# Indicates whether or not the patch described by the configuration has
	# readme documentation.
	def hasPatchReadMe(this):
		return (this.config["Patch"]["ReadMeFileType"] != "NONE")
	
	#---------------------------------------------------------------------------#
	# Displays the patch's impact, all the objects it affects.
	def showImpacts(this, debug=False):
		patch_nr = int(this.config["Patch"]["Number"])
		
		tmp_str = ' Impacts for Patch ' + str(patch_nr) + ' as it is right now '
		print '='*len(tmp_str)
		print tmp_str
		print '='*len(tmp_str)
		
		dep_tracker = PatchDependencyTracker(debug)
		dep_tracker.setShowDependencyCalculation(True)
		
		inital_patch_impacts = dep_tracker.getImpactedObjects(patch_nr)
		inital_patch_impacts.printKeyLists()
		
		#Now look for any missing objects that are not referenced in the patch as it stands,
		#but ARE present in the patches it collides with.
		#
		#This is a sanity check to detect errors in patch configurations.
		#It would be easy to accidentally leave out a source file from a dependent patch.
		#
		#Traverse the dependent patches' configurations and pull in a detailed list of 
		#their impacted objects.
		#Compare against this patch.
		#List the missing ones.
		print ''
		print 'Patch Impact calculation as follows: type->impact [patch numbers impact is found in]'
		(patch_list, impacts_keyed_on_patch_nr) = dep_tracker.buildupDependencies(patch_nr, True, inital_patch_impacts)
		
		tmp_str = ' Missing Items sanity check '
		print '='*len(tmp_str)
		print tmp_str
		print '='*len(tmp_str)
		print 'The patch collides with the following other patches:'
		print patch_list
		if (len(dep_tracker.include_patch_numbers) > 0):
			print 'The following patch numbers are always included:'
			print dep_tracker.include_patch_numbers
		if (len(dep_tracker.exclude_patch_numbers) > 0):
			print 'The following patch numbers are always excluded:'
			print dep_tracker.exclude_patch_numbers
		print 'Now look for any missing items in this patch....'
		print ''
		
		
		full_impacts = ImpactsTracker()
		for patch_num in patch_list:
			impacts = impacts_keyed_on_patch_nr[patch_num]
			full_impacts.addAllImpacts(impacts)

		got_missing = False
		item_tuples = inital_patch_impacts.getNotContainsList(full_impacts)
		for tuple in item_tuples:
			print '\tMISSING ITEM: "' + tuple[0] + '"'
			got_missing = True
			if (tuple[1] is not None):
				print '\t\tderives "' + tuple[1] + '"'
		
		if not got_missing:
			print '  No missing items found.'

		print ''

		#Now look for any duplicate objects that are listed more than once
		#
		#This is a sanity check to detect errors in patch configurations.
		#It would be easy to accidentally repeate a source file.
		#
		#Traverse the impacted objects and report duplicate items.
		
		tmp_str = ' Duplicate Items sanity check '
		print '='*len(tmp_str)
		print tmp_str
		print '='*len(tmp_str)
		print ''
		
		got_duplicates = False
		duplicates_list = inital_patch_impacts.getDuplicates()
		for item in duplicates_list:
			print '\tDUPLICATE ITEM: "' + item + '"'
			got_duplicates = True

		if not got_duplicates:
			print '  No duplicate items found.'

		if got_duplicates or got_missing:
			print ''
			print 'NOTE:'
			if got_missing:
				print 'There are some missing items. Previous patches (colliding with this one)'
				print 'included some content that this patch does not. This must be fixed.'
				print ''
			if got_duplicates:
				print 'There are duplicate entries specified in this patch. These should be removed.'
				print ''
		else:
			print ''
			print 'The patch is looking ok - no missing or duplicate items found.'
			print ''

			
	#---------------------------------------------------------------------------#
	# Displays the patch dependencies.
	def showDependencies(this, debug=False):
		patch_nr = int(this.config["Patch"]["Number"])
		
		tmp_str = ' Dependencies for Patch ' + str(patch_nr) + ' '
		print '='*len(tmp_str)
		print tmp_str
		print '='*len(tmp_str)
		print ''

		dep_tracker = PatchDependencyTracker(debug)
		
		dep_tracker.printDependencyOutput(patch_nr)
	
	#---------------------------------------------------------------------------#
	# Displays the patch dependencies.
	def buildNewBuildFile(this):
		patch_nr = int(this.config["Patch"]["Number"])
		
		tmp_str = ' Dependencies for Patch ' + str(patch_nr) + ' '
		print '='*len(tmp_str)
		print tmp_str
		print '='*len(tmp_str)
		print ''

		dep_tracker = PatchDependencyTracker()
		
		dep_tracker.printNewFile(patch_nr)
	
	#---------------------------------------------------------------------------#
	# Ensures that the "Database" configuration option is converted to a
	# standard format if the datasource was omitted, i.e. "realtime" is implied.
	def formatDatabase(this):
		if (not this.config.has_key("Database")):
			return
	
		if (type(this.config["Database"]) is types.DictionaryType):
			this.config["Database"] = [("realtime", this.config["Database"])]
			
#==============================================================================#
# PatchDependencyTracker
#==============================================================================#

class PatchDependencyTracker:
	def __init__(this, debugmode=False):
		this.debug = debugmode
		this.warnings = {}
		this.sh = Shell.Shell(False)
		this.include_patch_numbers = []
		this.exclude_patch_numbers = []
		this.show_dependency_calc = False
		
	WARNING_STATEMENT	= 'WARNING_STATEMENT'
	WARNING_SQL			= 'WARNING_SQL'
	WARNING_DATA		= 'WARNING_DATA'

	#---------------------------------------------------------------------------#
		
	def getPatchDirectory(this, patch_nr):
		patch_nr_str = this.paddedPatchNum(patch_nr)
		return "..\\" + "Patch_" + patch_nr_str
	
	#---------------------------------------------------------------------------#
	
	def debugPrint(this, msg):
		if this.debug:
			print msg
			
	#---------------------------------------------------------------------------#
	
	def depCalcPrint(this, msg):
		if this.debug or this.show_dependency_calc:
			print msg
			
	#---------------------------------------------------------------------------#
	
	def setShowDependencyCalculation(this, value=True):
		this.show_dependency_calc = value
		
	#---------------------------------------------------------------------------#
	
	def paddedPatchNum(this, patch_nr):
		patchnum_str = str(patch_nr)
		while len(patchnum_str) < 3:
			patchnum_str = '0' + patchnum_str
		return patchnum_str
	
	#---------------------------------------------------------------------------#
	# Returns a dictionary of python items in a file
	def loadPythonFile(this, file_name):
		this.debugPrint('PatchDependencyTracker.loadPythonFile() from file '+file_name)
		
		if (not os.path.isfile(file_name)):
			raise Exception("The specified file '" + file_name + "' is not a file")
		
		old_sys_argv = sys.argv
		new_sys_argv = [sys.argv[0], 'process']
		
		sys.argv = new_sys_argv
		glob_dict = {}
		loc_dict = {}
		execfile(file_name, glob_dict, loc_dict)
		sys.argv = old_sys_argv
		
		return loc_dict
	
	#---------------------------------------------------------------------------#
	
	def loadConfig(this, file_name, patch_nr):
		this.debugPrint('PatchDependencyTracker.loadConfig() from file '+file_name)
		
		loc_dict = this.loadPythonFile(file_name)
		
		#A sanity check to ensure the patch dir and patch config specify the same patch number.
		patch_number_in_config = loc_dict["config"]["Patch"]["Number"]
		if int(patch_number_in_config) != patch_nr:
			raise Exception("The specified file '" + file_name + "' specifies a different patch number than expected (" + patch_number_in_config + ")")
			
		return loc_dict["config"]
	
	#---------------------------------------------------------------------------#
	# If a file named 'patch_config.py' exists
	# Patch Config must contain a dictionary called 'patch_config'
	# The following are valid keys in the dictionary: 
	#		IncludePatches - a list of integers representing patch numbers to include (even if not in dependency chain).
	#		ExcludePatches - a list of integers representing patch numbers that will never be included (even if dependent).
	def loadInitialBuildPatchConfig(this, file_name, patch_nr):
		this.debugPrint('PatchDependencyTracker.loadInitialBuildPatchConfig() from file '+file_name)
		
		include_list = []
		exclude_list = []
			
		if (not os.path.isfile(file_name)):
			return (include_list, exclude_list)
		
		loc_dict = this.loadPythonFile(file_name)
		
		if not loc_dict.has_key('patch_config'):
			return (include_list, exclude_list)
		config = loc_dict['patch_config']
		
		if config.has_key('IncludePatches'):
			include_list = config['IncludePatches']
			if type(include_list) is not types.ListType:
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
							"IncludePatches",
							"<None>",
							"List")
		
		if config.has_key('ExcludePatches'):
			exclude_list = config['ExcludePatches']
			if type(exclude_list) is not types.ListType:
				raise RealtimeAppBuilderExceptions.ConfigKeyTypeInvalid(
							"ExcludePatches",
							"<None>",
							"List") 
		
		this.debugPrint('Including: '+str(include_list)+ ' Excluding: '+ str(exclude_list))
		
		return (include_list, exclude_list)
	
	#---------------------------------------------------------------------------#
	
	def getClassesFromPatchContents(this, impacts_tracker):
		this.debugPrint('PatchDependencyTracker.getClassesFromPatchContents()')
		
		contents = impacts_tracker.getConfigItem("Content")
		if contents is None:
			return
		
		# All this pain is to get the directory of the classes.
		class_dir_path = this.sh.joinPaths('..','..','..','build','classes')
		patch_cfg = impacts_tracker.getConfigItem("Patch")
		if patch_cfg is not None and patch_cfg.has_key("ClassFileSource"):
			class_dir_path = patch_cfg["ClassFileSource"]
		
		for entry in contents:
			section = entry[0]
			if len(entry) == 2:
				condition_list = None
				operation_list = entry[1]
			else:
				condition_list = entry[1]
				operation_list = entry[2]
			
			if section == "ClassFiles":
				for op_tuple in operation_list:
					operation = op_tuple[0]
					class_file = op_tuple[1]
					impact = impacts_tracker.addImpact(ImpactsTracker.CONTENT_CLASSFILES, class_file, op_tuple)
					impact.setConditions(condition_list)
					if string.lower(operation) != string.lower("INSTALL"):
						impact.setIgnoreForDependencyCheck()
						continue
					
					# if there is a * in the classfile we need to break it up into
					# its component files and add each file as a derived impact.
					star_pos = class_file.find('*')
					if (star_pos <= -1): # no * found. Our work is done.
						continue
					
					temp_class_dir_path = class_dir_path
					if len(op_tuple) > 2:
						temp_class_dir_path = op_tuple[2]
					
					if temp_class_dir_path.endswith('\\') or temp_class_dir_path.endswith('/'):
						temp_class_dir_path = temp_class_dir_path[:-1]
					
					package_path = this.sh.joinPaths(
											temp_class_dir_path,
											this.sh.packageToPath(class_file[:star_pos]))
					
					if (not this.sh.exists(package_path)):
						continue # no such directory exists, our work is done.
					
					file_list = this.sh.listFiles(package_path)
					for file in file_list:
						class_name = file[len(temp_class_dir_path)+1:]
						if class_name.endswith('.class'):
							class_name = class_name[:-len('.class')]
						class_name = class_name.replace("\\", ".")
						class_name = class_name.replace("/", ".")
						impacts_tracker.addDerivedImpact(
													impact,
													ImpactsTracker.CONTENT_CLASSFILES,
													class_name,
													("INSTALL", class_name))
						
	
	#---------------------------------------------------------------------------#
	
	def normalizeToDestinationFileSpec(this, source, destination):
		sh = Shell.Shell(False)
		source = sh.absPath(source);
		# If the source pattern for the file contains a wildcard
		# character then find the part of the path up to the 
		# position of the wildcard character (non-inclusive).
		if (RealtimeAppBuilder.isWildCarded(source)):
			abs_source = source[0:source.find("*")]
			abs_source = source[0:abs_source.rfind("\\") + 1]
			file = source[len(abs_source):]
		else:
			abs_source = sh.splitPath(source)[0]
			file = sh.splitPath(source)[1]
		
		destination_file = sh.splitPath(destination)[1]
		if (destination_file == ""):
			destination_file = sh.joinPaths(
				destination,
				file)
		else:
			destination_file = destination
			
		return destination_file

	#---------------------------------------------------------------------------#
	# Return a lower case list of the files
	def getFilesFromPatchContents(this, impacts_tracker):
		this.debugPrint('PatchDependencyTracker.getFilesFromPatchContents()')
		
		contents = impacts_tracker.getConfigItem("Content")
		if contents is None:
			return
		
		for entry in contents:
			section = entry[0]
			if section == "Files":
				if len(entry) == 2:
					condition_list = None
					operation_list = entry[1]
				else:
					condition_list = entry[1]
					operation_list = entry[2]
	
				for details in operation_list:
					operation = details[0]
					if string.lower(operation) == string.lower("INSTALL"):
						file_name = this.normalizeToDestinationFileSpec(details[2],details[3])
						lowercase_fn = string.lower(file_name)
						impact = impacts_tracker.addImpact(ImpactsTracker.CONTENT_FILES, lowercase_fn, details)
						impact.setConditions(condition_list)
					else: # REMOVE
						lowercase_fn = string.lower(details[2])
						impact = impacts_tracker.addImpact(ImpactsTracker.CONTENT_FILES, lowercase_fn, details)
						impact.setConditions(condition_list)
						impact.setIgnoreForDependencyCheck()
		
	#---------------------------------------------------------------------------#
	def getSQLImpactsFromPatchContents(this, impacts_tracker):
		this.debugPrint('PatchDependencyTracker.getSQLImpactsFromPatchContents()')
		
		contents = impacts_tracker.getConfigItem("Content")
		if contents is None:
			return
		patch_nr = impacts_tracker.patch_nr
		base_directory = this.getPatchDirectory( patch_nr )
		
		#---- Step 1: Obtain all files mentioned under Content->SQL structure
		
		#How it works:
		#  Examine all the SQL items under the contents key.
		#  These items use wild card filespecs.
		#  Convert them into a real list of files.
		#  Then use the SQLSplitter to parse them and make a list of objects.
		#  These objects are the impacted items.
		primary_impact_per_datasrc = {}
		
		for content_item in contents:
			type_of_item = content_item[0]
			if type_of_item is not "SQL":
				continue
			
			#set defaults
			datasource_name = "realtime"
			conditions = None
			if len(content_item) == 2: # 2 items
				# no datasource defined so use default.
				actions = content_item[1]
			elif len(content_item) == 3: # 3 items
				if (type(content_item[1]) is types.StringType):
					datasource_name = content_item[1]
				elif (type(content_item[1]) is types.ListType):
					conditions = content_item[1]
				actions = content_item[2]
			else: # 4 items
				datasource_name = content_item[1]
				conditions = content_item[2]
				actions = content_item[3]
				
			if not primary_impact_per_datasrc.has_key(datasource_name):
				primary_impact_per_datasrc[datasource_name] = []
				
			for action in actions:
				operation = action[0]
				filespec = action[1]
				platform = RealtimeAppBuilder.ALL_PLATFORMS
				if len(action) == 3:
					platform = action[2]
				if string.lower(operation) == string.lower("FILE"):
					# The actual entry we want to keep so we can add it in again later, but it is not to be used
					# during the dependency check. Only the derived values will be used.
					primary_impact = impacts_tracker.addImpact(
												ImpactsTracker.CONTENT_SQL,
												filespec,
												action,
												(datasource_name,platform))
					primary_impact.setIgnoreForDependencyCheck()
					primary_impact.setConditions(conditions)
					primary_impact_per_datasrc[datasource_name].append(primary_impact)
				else:
					this.appendWarning(patch_nr, PatchDependencyTracker.WARNING_STATEMENT)
					primary_impact = impacts_tracker.addImpact(
												ImpactsTracker.CONTENT_SQL,
												str(action),
												action,
												(datasource_name,platform))
					primary_impact.setIgnoreForDependencyCheck()
					primary_impact.setIgnoreForMissingCheck()
					primary_impact.setConditions(conditions)
						
		for datasource_name, impacts in primary_impact_per_datasrc.iteritems():
			
			if len(impacts) == 0:
				continue
			
			this.debugPrint('Datasource "' + datasource_name + '":')
			input_files = []
			
			#---- Step 2: Check that there are files for this datasource
			for impact in impacts:
				files = glob.glob(base_directory + os.path.sep + impact.key)
				input_files.extend(files)
				
			if len(input_files) == 0: 
				error_str = 'Some data files were expected for datasource "' + datasource_name + '" in path "' + base_directory + \
				'" - but there is none! Build output is examined for this step....perhaps the patch is not built yet?'
				print "WARNING: "+ error_str
				continue
				#raise error_str 
			
			this.debugPrint('input_files:')
			for idx in range(0, len(input_files)):
				this.debugPrint(str(idx) + ') ' + input_files[idx])
			
			seen_sql_objects = [] #keep track of which sql objects we have seen already
			
			#---- Step 3: 
			for original_impact in impacts:
				files = glob.glob(base_directory + os.path.sep + original_impact.key)
				if len(files) == 0:
					continue
				
				sql_splitter = SQLSplitter.SQLSplitter(datasource_name, files, None, None)
				sql_splitter.processFiles()
			
				for object_type in sql_splitter.object_groups.keys():
					object_dict = sql_splitter.checkDependencies(sql_splitter.object_groups[object_type])
					for obj_id in object_dict.keys():
						obj = object_dict[obj_id]
						item_name = datasource_name + '.' + obj["NAME"] + '(' + object_type + ')'
						if not item_name in seen_sql_objects:
							seen_sql_objects.append(item_name)
							derived_impact = impacts_tracker.addDerivedImpact(
														original_impact,
														ImpactsTracker.CONTENT_SQL,
														item_name,
														obj)
						if "TYPE" in obj and obj["TYPE"] == 'SQL':
							this.appendWarning(patch_nr, PatchDependencyTracker.WARNING_SQL)
							derived_impact.setIgnoreForDependencyCheck()
							derived_impact.setIgnoreForMissingCheck()
						if "TYPE" in obj and obj["TYPE"] == 'DATA':
							this.appendWarning(patch_nr, PatchDependencyTracker.WARNING_DATA)
							derived_impact.setIgnoreForDependencyCheck()
							derived_impact.setIgnoreForMissingCheck()
	
	#---------------------------------------------------------------------------#
	def getProcsFromPatchStoredProcs(this, impacts_tracker):
		this.debugPrint('PatchDependencyTracker.getProcsFromPatchStoredProcs()')
		
		stored_procs = impacts_tracker.getConfigItem(ImpactsTracker.STORED_PROCEDURE)
		
		if (stored_procs is None or 
			not len(stored_procs) > 0):
			# No work to be done here. Move along.
			return
		
		for tuple_struct in stored_procs:
			datasource = tuple_struct[0]
			proc_list = tuple_struct[1]
			for proc_tuple in proc_list:
				proc_name = None
				target_platform = None
				if type(proc_tuple) is types.TupleType and len(proc_tuple) > 1:
					proc_name = proc_tuple[0]
					target_platform = proc_tuple[1]
				else:
					proc_name = proc_tuple
					target_platform = RealtimeAppBuilder.ALL_PLATFORMS
				key = datasource +'.'+ proc_name # assume procs with same name are always on same platforms as far as dependency checkin is concerned
				original_impact = impacts_tracker.addImpact(
							ImpactsTracker.STORED_PROCEDURE, 
							key,				# key for stored procedure is db + platform + procname
							proc_tuple, 	# The entry that will be added into a patch (original proc tuple)
							(datasource,target_platform,proc_name))
				item_name = datasource + '.' + proc_name + '(PROCEDURE)' # Check against previous procedure changes
				impacts_tracker.addDerivedImpact(
									original_impact,
									ImpactsTracker.CONTENT_SQL, 
									item_name,
									None)	# no sql object since the procedures are automatically created.


	#---------------------------------------------------------------------------#
	def getFuncsFromPatchDatabaseFunctions(this, impacts_tracker ):
		this.debugPrint('PatchDependencyTracker.getFuncsFromPatchDatabaseFunctions()')
		
		db_func = impacts_tracker.getConfigItem(ImpactsTracker.DATABASE_FUNCTION)
		
		if (db_func is None or 
			not len(db_func) > 0):
			# No work to be done here. Move along.
			return
	
		for tuple_struct in db_func:
			datasource = tuple_struct[0]
			func_list = tuple_struct[1]
			for func_tuple in func_list:
				func_name = None
				target_platform = None
				if type(func_tuple) is types.TupleType and len(func_tuple) > 1:
					func_name = func_tuple[0]
					target_platform = func_tuple[1]
				else:
					func_name = func_tuple
					target_platform = RealtimeAppBuilder.ALL_PLATFORMS
				key = datasource +'.'+ func_name  # assume procs with same name are always on same platforms as far as dependency checkin is concerned
				original_impact = impacts_tracker.addImpact(
							ImpactsTracker.DATABASE_FUNCTION, 
							key,				# key for stored procedure is db + platform + procname
							func_tuple, 	# The entry that will be added into a patch (original proc tuple)
							(datasource,target_platform,func_name))
				item_name = datasource + '.' + func_name + '(FUNCTION)' # Check against previous procedure changes
				impacts_tracker.addDerivedImpact(
									original_impact,
									ImpactsTracker.CONTENT_SQL, 
									item_name,
									None)	# no object since the functions are automatically generated.
	
	#---------------------------------------------------------------------------#
	# Adds impacts and derived impacts for Patched Events to the 
	# impact tracker.
	def getEventsFromPatchEvents(this, impacts_tracker):
		this.debugPrint('PatchDependencyTracker.getEventsFromPatchEvents()')
		
		events = impacts_tracker.getConfigItem(ImpactsTracker.EVENTS)
		
		if (events is None or 
			not events.has_key("EventsIncluded") or
			not len(events["EventsIncluded"]) > 0):
			# No work to be done here. Move along.
			return
		
		patch = impacts_tracker.getConfigItem("Patch")
		
		if not patch.has_key("DatabaseScriptsSource"):
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Patch",
				"DatabaseScriptsSource")
			return
		database_scripts_source = patch["DatabaseScriptsSource"]
		
		events_package = ""
		if events.has_key("EventsPackage"):
			events_package = events["EventsPackage"]
		elif patch.has_key("JavaBasePackage"):
			events_package = patch["JavaBasePackage"] + ".eventrecorder"
		else:
			raise RealtimeAppBuilderExceptions.ConfigKeyMissing("Patch",
				"JavaBasePackage")
			return 
		
		include_description_files = True
		if (events.has_key("IncludeDescriptionFiles")):
			include_description_files = events["IncludeDescriptionFiles"]
		
		include_messages_dll = True
		if (events.has_key("IncludeMessagesDll")):
			include_messages_dll = events["IncludeMessagesDll"]
		
		messages_dll_path = this.sh.joinPaths("..","..","..","build","bin")
		if (events.has_key("MessagesDllPath")):
			messages_dll_path = events["MessagesDllPath"]
		
		#---- Build up primary impacts
		for event_name in events["EventsIncluded"]:
			original_impact = impacts_tracker.addImpact(
									ImpactsTracker.EVENTS, 
									event_name,	# key for events
									event_name, 	# The entry that will be added into a patch
									(database_scripts_source, events_package, include_description_files, include_messages_dll, messages_dll_path))
			original_impact.setIgnoreForDependencyCheck()
			
			#---- Build up derived impacts
			class_file = "%s.events.%s" % (events_package, event_name)
			impacts_tracker.addDerivedImpact(
									original_impact,
									ImpactsTracker.CONTENT_CLASSFILES, 
									class_file,
									("INSTALL", class_file))
		
		#---- Build up event non-specific impact. 
		# This is used as a reference for where the derived impacts come from.
		event_impact = Impact()
		event_impact.setImpact(ImpactsTracker.EVENTS, "__ALL__", (database_scripts_source, events_package, include_description_files, include_messages_dll, messages_dll_path)) 
		event_impact.setIgnoreForDependencyCheck()
		event_impact.setIgnoreForMissingCheck()
		
		#---- Build up derived impact for description (EventDescriptions*.properties) files
		if (include_description_files):
			package_path = this.sh.packageToPath(events_package)
			
			class_file_source = this.sh.joinPaths("..","..","..","build","class")
			if (patch.has_key("ClassFileSource")):
				class_file_source = patch["ClassFileSource"]
			
			# include event description file(s) in the "Content" configuration
			# option
			source_dir = this.sh.joinPaths(
				class_file_source,
				package_path,
				"events",
				"EventDescriptions*.properties")
			
			build_environ_outputdir = this.sh.joinPaths(".","build")
			if (patch.has_key("BuildOutputDir")):
				build_environ_outputdir = patch["BuildOutputDir"]
				
			# the description files will be copied to the build directory during
			# 'buildEvents'
			target_dir = this.sh.joinPaths(
				build_environ_outputdir,
				"classes",
				package_path,
				"events")
			
			for descr_file in glob.glob(source_dir):
				dest = this.sh.joinPaths(
							"${postilion.dir}",
							impacts_tracker.getApplicationDir(),
							"java",
							"classes",
							package_path,
							"events",
							this.sh.splitPath(descr_file)[1])
				tuple = \
					(
						"INSTALL",
						"Event descriptions file",
						this.sh.joinPaths(
							target_dir,
							this.sh.splitPath(descr_file)[1]),
						dest,
					)
				impacts_tracker.addDerivedImpact(
						event_impact,
						ImpactsTracker.CONTENT_FILES, 
						dest,
						tuple)

		#---- Build up derived impact for messages.dll

		if (include_messages_dll):
			
			messages_dll = this.sh.joinPaths(messages_dll_path, "messages.dll")
			
			dest = this.sh.joinPaths(
						"${postilion.dir}",
						impacts_tracker.getApplicationDir(),
						"bin",
						"messages.dll")
			
			tuple = \
				(
					"INSTALL",
					"Windows EventLog messages library",
					messages_dll,
					dest,
				)
			
			impacts_tracker.addDerivedImpact(
						event_impact,
						ImpactsTracker.CONTENT_FILES, 
						dest,
						tuple)

		# Ignore adding realtime datasource since this is not checked as 
		# dependency.
		# Ignore adding sql data upgrade for events since these are ignored
		# for dependency checking.


	#---------------------------------------------------------------------------#
	# Adds impacts and derived impacts for Patched documentation to the 
	# impact tracker.
	def getDocsFromPatchDocs(this, impacts_tracker):
		this.debugPrint('PatchDependencyTracker.getDocsFromPatchDocs()')
		
		patch_documentation = impacts_tracker.getConfigItem(ImpactsTracker.PATCH_DOCUMENTATION)
		
		if (patch_documentation is None or 
			not patch_documentation.has_key("DocsIncluded") or
			not len(patch_documentation["DocsIncluded"]) > 0):
			# No work to be done here. Move along.
			return
		
		#---- Build up primary impact
		docs_source = this.sh.joinPaths("..","..","..","build","doc")
		if (patch_documentation.has_key("DocsSource")):
			docs_source = patch_documentation["DocsSource"]
		
		docs_target = this.sh.joinPaths(
			"${postilion.dir}",
			impacts_tracker.getApplicationDir(),
			"doc")	
		if (patch_documentation.has_key("DocsTarget")):
			docs_target = patch_documentation["DocsTarget"]
		
		for file_name in patch_documentation["DocsIncluded"]:
			lowercase_fn = string.lower(this.sh.joinPaths(docs_target,file_name))
			original_impact = impacts_tracker.addImpact(
									ImpactsTracker.PATCH_DOCUMENTATION, 
									lowercase_fn,	# key for files is the doc target + filename
									file_name, 		# The entry that will be added into a patch
									(docs_source, docs_target)) # used for comparing different patch documentation groups
			original_impact.setIgnoreForDependencyCheck()
			
			#---- Build up derived impacts
			impacts_tracker.addDerivedImpact(
									original_impact,
									ImpactsTracker.CONTENT_FILES, 
									lowercase_fn,
									(
										"INSTALL",
										"Documentation "+file_name+" file",
										this.sh.joinPaths(docs_source,file_name), 
										this.sh.joinPaths(docs_target,file_name)
									))

	#---------------------------------------------------------------------------#
	# Adds impacts and derived impacts for Patched Delphi Consoles to the 
	# impact tracker.
	def getConsolesFromPatchConsoles(this, impacts_tracker):
		this.debugPrint('PatchDependencyTracker.getConsolesFromPatchConsoles()')
		
		consoles = impacts_tracker.getConfigItem(ImpactsTracker.CONSOLES)
		
		if (consoles is None or 
			not consoles.has_key("ConsolesIncluded") or
			not len(consoles["ConsolesIncluded"]) > 0):
			# No work to be done here. Move along.
			return
		
		#---- Build up primary impact
		consoles_source = this.sh.joinPaths("..","..","..","build","bin")
		if (consoles.has_key("ConsolesSource")):
			consoles_source = consoles["ConsolesSource"]
		
		consoles_target = this.sh.joinPaths(
			"${postilion.dir}",
			impacts_tracker.getApplicationDir(),
			"bin")	
		if (consoles.has_key("ConsolesTarget")):
			consoles_target = consoles["ConsolesTarget"]
		
		include_help_file = True
		if (consoles.has_key("IncludeHelpFile")):
			include_help_file = consoles["IncludeHelpFile"]
		
		include_exe_file = True
		if (consoles.has_key("IncludeExeFile")):
			include_exe_file = consoles["IncludeExeFile"]
		
		for console_name in consoles["ConsolesIncluded"]:
			lowercase_console_name = string.lower(console_name)
			
			original_impact = impacts_tracker.addImpact(
									ImpactsTracker.CONSOLES, 
									lowercase_console_name,	# key for files is just the console name
									console_name, 		# The entry that will be added into a patch
									(consoles_source, consoles_target, include_help_file, include_exe_file)) # used for comparing different patch documentation groups
			original_impact.setIgnoreForDependencyCheck()
			
			#---- Build up derived impacts
			if (include_exe_file):
				exe_file = console_name+".exe"
				lowercase_exe_file = string.lower(this.sh.joinPaths(consoles_target,exe_file))
				impacts_tracker.addDerivedImpact(
										original_impact,
										ImpactsTracker.CONTENT_FILES, 
										lowercase_exe_file,
										(
											"INSTALL",
											"Console "+exe_file+" file",
											this.sh.joinPaths(consoles_source,exe_file), 
											this.sh.joinPaths(consoles_target,exe_file)
										))
			
			if (include_help_file):
				hlp_file = console_name+".hlp"
				lowercase_hlp_file = string.lower(this.sh.joinPaths(consoles_target,hlp_file))
				impacts_tracker.addDerivedImpact(
										original_impact,
										ImpactsTracker.CONTENT_FILES, 
										lowercase_hlp_file,
										(
											"INSTALL",
											"Console "+hlp_file+" file",
											this.sh.joinPaths(consoles_source,hlp_file), 
											this.sh.joinPaths(consoles_target,hlp_file)
										))

	#---------------------------------------------------------------------------#
					
	def getImpactedObjects(this, patch_nr):
		this.debugPrint('PatchDependencyTracker.getImpactedObjects() for patch_nr = ' + str(patch_nr))
		
		try :
			initial_patch_dir = this.getPatchDirectory( patch_nr )
			build_file = this.sh.joinPaths(initial_patch_dir,"build.py")
			initial_config = this.loadConfig(build_file,  patch_nr)
			
			# Now we build up a structure to make it easier to compare the contents of different patches
			
			impacts_tracker = ImpactsTracker()
			impacts_tracker.setPatchConfig(patch_nr, initial_config)
			
			this.getClassesFromPatchContents( impacts_tracker )
			this.getFilesFromPatchContents( impacts_tracker )
			this.getSQLImpactsFromPatchContents( impacts_tracker )
			
			this.getProcsFromPatchStoredProcs( impacts_tracker )
			this.getFuncsFromPatchDatabaseFunctions( impacts_tracker )
			this.getEventsFromPatchEvents( impacts_tracker )
			this.getDocsFromPatchDocs( impacts_tracker )
			this.getConsolesFromPatchConsoles( impacts_tracker )
			
			return impacts_tracker
		except Exception, error:
			print "Error has occurred while collecting impacts for patch number "+ str(patch_nr)
			print error
			raise
	
	#---------------------------------------------------------------------------#
	# Use a recursive process to calculate dependencies of the patch. There is no
	# return parameter, but instead the variable interrogated_patch_dict will 
	# contain the list of patches that need to be included such that all files 
	# are contained.
	# (The mechanism used to calculate dependencies is more general than just 
	# checking classfiles and should also apply for other files)
	def calculateDependencies(this, patch_nr, impacts_keyed_on_patch, initial_files, remaining_files, interrogated_patch_dict):
		this.depCalcPrint( "*** Patch " + str(patch_nr) + " ***" )
		dependent_patches = {}		# could also use a Set here since only interested in the keys, not the values
		for file_name in initial_files:
			if not remaining_files.has_key( file_name ):
				this.depCalcPrint( file_name + " [---]" )
				continue
			found_in_patches_tmp = remaining_files[ file_name ]
			# remove the current patch from this list
			found_in_patches = []
			for p in found_in_patches_tmp:
				if not p == patch_nr:
					found_in_patches.append(p)
					# add to the list of dependent patches
					dependent_patches[p] = ""
			found_str = "[---]"
			if len(found_in_patches) > 0:
				found_str = str(found_in_patches)
			this.depCalcPrint( file_name + " " + found_str )
			# remove this file from the remaining list
			del remaining_files[ file_name ]
		this.depCalcPrint( "" )
		
		# We now have a list of patches that these files are dependent on.
		# Find out the files that are part of those files and find out 
		# the dependencies for those patches.
		for patch in dependent_patches.keys():
			# Check if this patch has already had its dependencies checked.
			if not interrogated_patch_dict.has_key( patch ):
				# Flag this patch as having been interrogated
				impact = impacts_keyed_on_patch[ patch ]
				interrogated_patch_dict[ patch ] = impact
				this.calculateDependencies( patch, impacts_keyed_on_patch, impact.getRefKeyListForDepCheck(), remaining_files, interrogated_patch_dict )
			
	#---------------------------------------------------------------------------#
	# Returns a list of all previous patches this patch is dependent on in patch_list
	# Also returns the impacts of all those previous patches including the current patch
	def buildupDependencies(this, patch_nr, suppress_warnings=False, initial_patch_impacts=None):
		if initial_patch_impacts is None: 
			initial_patch_impacts = this.getImpactedObjects(patch_nr)
			
		# we never ignore the initial (i.e. current) patch number
		initial_patch_dir = this.getPatchDirectory( patch_nr )
		(include_list, exclude_list) = this.loadInitialBuildPatchConfig(
													this.sh.joinPaths(initial_patch_dir,'patch_config.py'), 
													patch_nr)
		this.include_patch_numbers = include_list
		this.exclude_patch_numbers = exclude_list
		
		if not initial_patch_impacts.hasImpacts():
			print "Patch " + str(patch_nr) + " has no files. It has no dependencies."
			return [[],{}]
	
		# For all previous patches:
		# Build up a list of all impacts, hashed on the patch number, as well
		# as patch numbers keyed on a unique descriptor for the impacted elements (derived and not derived).
		impacts_keyed_on_patch = {}
		patches_keyed_on_item = {}
		# Patches are released in ascending order. Examine all patches with lesser patch numbers.
		min_patch_number = 1
		
		patch_nr_i = patch_nr - 1  # skip the current patch
		while patch_nr_i >= min_patch_number:
			patch_build_file = this.sh.joinPaths(this.getPatchDirectory(patch_nr_i),"build.py")
			if not os.path.isfile( patch_build_file ):
				if not suppress_warnings:
					print 'WARNING:   There is a GAP in the patch definitions! No patch config for Patch ' + str(patch_nr_i) + ' was found.'
				patch_nr_i = patch_nr_i - 1
				continue
			
			if patch_nr_i in exclude_list: # exclude certain patch numbers
				print 'Ignoring Patch ' + str(patch_nr_i) +' since it is to be excluded.'
				patch_nr_i = patch_nr_i - 1
				continue
			
			patch_i_impacts = this.getImpactedObjects(patch_nr_i)
			
			if patch_i_impacts.hasImpacts():
				impacts_keyed_on_patch[patch_nr_i] = patch_i_impacts
				all_files = patch_i_impacts.getRefKeyListForDepCheck()
				for item in all_files:
					patch_list = []
					if patches_keyed_on_item.has_key( item ):
						patch_list = patches_keyed_on_item[ item ]
					patch_list.append( patch_nr_i )
					patches_keyed_on_item[item] = patch_list
			else:
				print 'WARNING:   Apparently Patch ' + str(patch_nr_i) + ' has no impacted objects at all!'
				
			patch_nr_i = patch_nr_i - 1
		
		# Build up a list of patches that need to be included
		patches_to_include = {}
		this.calculateDependencies(patch_nr, impacts_keyed_on_patch, initial_patch_impacts.getRefKeyListForDepCheck(), patches_keyed_on_item, patches_to_include)
		
		# Add extra included items always
		for patch_number in include_list:
			if not patches_to_include.has_key(patch_number):
				this.calculateDependencies(patch_number, impacts_keyed_on_patch, impacts_keyed_on_patch[patch_number].getRefKeyListForDepCheck(), patches_keyed_on_item, patches_to_include)
				patches_to_include[patch_number] = impacts_keyed_on_patch[patch_number]
		
		patch_list = patches_to_include.keys()
		patch_list.sort()
		patch_list.reverse()
		
		# Also add original patch for prosperity 
		# Note: Initial patch number is not included in patch_list
		patches_to_include[patch_nr] = initial_patch_impacts
		
		return [patch_list, patches_to_include]
		
	#---------------------------------------------------------------------------#
		
	def appendWarning(this, patch, warning):
		patch = this.paddedPatchNum(patch)
		if this.warnings is None:
			this.warnings = {}
		if warning in this.warnings:
			if not patch in this.warnings[warning]:
				this.warnings[warning].append(patch)
		else:
			this.warnings[warning] = [patch]
	
	#---------------------------------------------------------------------------#
		
	def printWarnings(this, patch_nr):
		if not this.warnings is None and not len(this.warnings)==0:
			# Only print warnings if this patch includes at least one SQL specification
			# that can't be checked automatically
			contains_warning = False
			for warning in this.warnings:
				if this.paddedPatchNum(patch_nr) in this.warnings[warning]:
					contains_warning = True
					continue
			if not contains_warning:
				return
				
			print ''
			tmp_str = ' WARNING: Manual intervention required. '
			print '='*len(tmp_str)
			print tmp_str
			print '='*len(tmp_str)
			patch_list = this.warnings.keys()
			patch_list.sort()
			patch_list.reverse()
			count = 1
			for warning in this.warnings.keys():
				print ''
				if warning == PatchDependencyTracker.WARNING_STATEMENT:
					print str(count).rjust(3) + ". Execute statement, 'STATEMENT', SQL content operations have been ignored. Please check for collisions manually."
					print "     The following patches contain 'STATEMENT' content operations:"
				elif warning == PatchDependencyTracker.WARNING_SQL:
					print str(count).rjust(3) + ". One or more SQL scripts contained objects of type 'SQL'. Collisions with these operations cannot be accurately determined automatically. Please check for collisions manually." 
					print "     The following patches contain 'SQL' objects:"
				elif warning == PatchDependencyTracker.WARNING_DATA:
					print str(count).rjust(3) + ". One or more SQL scripts contained objects of type 'DATA'. Collisions with these operations cannot be accurately determined automatically. Please check for collisions manually." 
					print "     The following patches contain 'DATA' objects:"
				else:
					print str(count).rjust(3) + "Unexpected warning recorded for the following patches:"
				warning_list = this.warnings[warning]
				patch_list = warning_list[0]
				for patch in warning_list[1:]:
					patch_list += ", " + patch
				print "     " + patch_list	
				count += 1

	#---------------------------------------------------------------------------#
		
	def printDependencyOutput(this, patch_nr):
		# Clear any previous warnings recorded
		this.warnings = {}
		[patch_list, impacted_objs_cached_dict] = this.buildupDependencies(patch_nr)
		print ""
		#---- Dump output for the user.
		if patch_list is None or len(patch_list) == 0:
			print "Congratulations, you're a winner. this patch is independent."
		else:
			print 'Patch ' + str(patch_nr) + ' collides with the following previous patches:'
			print patch_list
			if (len(this.include_patch_numbers) > 0):
				print 'The following patch numbers are always included:'
				print this.include_patch_numbers
			if (len(this.exclude_patch_numbers) > 0):
				print 'The following patch numbers are always excluded:'
				print this.exclude_patch_numbers
			print ''
			print '------- build.py "Contents" key sub-sections'
			print ''
			#The current patch becomes part of the information dump.
			patch_list.insert(0, patch_nr)
			
			printer = this.getPrinter()
			printer.setPatchInfo(patch_list,impacted_objs_cached_dict)
			printer.setTargetFile(None)
			printer.handleFilesToContentConfig(ImpactsTracker.CONTENT_CLASSFILES)
			printer.printMsg('\n--------\n')
			printer.handleFilesToContentConfig(ImpactsTracker.CONTENT_FILES)
			printer.printMsg('\n--------\n')
			printer.handleSqlToContentConfig(ImpactsTracker.CONTENT_SQL)
			printer.handleProceduresAndFunctions(ImpactsTracker.DATABASE_FUNCTION)
			printer.handleProceduresAndFunctions(ImpactsTracker.STORED_PROCEDURE)
			printer.handleEventsConsolesAndDocs(ImpactsTracker.EVENTS)
			printer.handleEventsConsolesAndDocs(ImpactsTracker.CONSOLES)
			printer.handleEventsConsolesAndDocs(ImpactsTracker.PATCH_DOCUMENTATION)
		
		# --- Print additional warnings	
		this.printWarnings(patch_nr)
		
	#---------------------------------------------------------------------------#
	def printNewFile(this, patch_nr):
		
		[patch_list, impacted_objs_cached_dict] = this.buildupDependencies(patch_nr)
		if patch_list is None or len(patch_list) == 0:
			print "Congratulations, you're a winner. this patch is independent."
			return
		patch_list.insert(0, patch_nr)
		printer = this.getPrinter()
		printer.setPatchInfo(patch_list, impacted_objs_cached_dict)
		printer.buildPatchFile()
		
	#---------------------------------------------------------------------------#
	# override this to use your own RealtimeAppPatchFilePrinter
	def getPrinter(this):
		printer = RealtimeAppPatchFilePrinter()
		# printer.setTargetFile('your_target_file.py')
		return printer
		
#==============================================================================#
# ImpactsTracker
#==============================================================================#
# Generic container which keeps track of the various impacts of a given patch.
# The type specific code is done in the patch dependency tracker.
class ImpactsTracker:
	
	def __init__(this, debugmode=False):
		this.debug = debugmode
		# Impacts that are in the patch file itthis these will be used to produce
		# the final file
		this.impacts = {}
		# Impacts that are derived from those listed in the patch e.g. SQL that
		# are not specifically written in the file.
		this.derived_impacts = {}
	
	# Impact types
	CONTENT_CLASSFILES  = "ClassFiles"
	CONTENT_FILES       = "Files"
	CONTENT_SQL         = "SQL"
	CONSOLES            = "Consoles"
	PATCH_DOCUMENTATION = "PatchDocumentation"
	STORED_PROCEDURE    = "StoredProcedures"
	DATABASE_FUNCTION   = "DatabaseFunctions"
	EVENTS              = "Events"
	
	#---------------------------------------------------------------------------#
	def debugPrint(this, msg):
		if this.debug:
			print msg
			
	#---------------------------------------------------------------------------#
	# Should be called directly after creating this tracker
	def setPatchConfig(this, patch_number, patch_config):
		this.patch_nr = patch_number
		this.config = patch_config
	
	#---------------------------------------------------------------------------#
	def getConfigItem(this, type):
		if (this.config is not None and this.config.has_key(type)):
			return this.config[type]
		else:
			return None
		
	#---------------------------------------------------------------------------#
	def getApplicationDir(this):
		patch_cfg = this.getConfigItem("Patch")
		if (patch_cfg is not None):
			if (patch_cfg.has_key("AppDirectory")):
				return patch_cfg["AppDirectory"]
			else:
				return patch_cfg["Application"].replace(" ","_").lower()
		return None
			
	#---------------------------------------------------------------------------#
	# Convenince method to create an impact and set the primary values and return
	# the impact so that the secondary values may be set.
	def addImpact(this, type, key, details, extra_details=None):
		this.debugPrint('ImpactsTracker.addImpact( primary type ... )')
		impact = Impact()
		impact.setImpact(type, key, details, extra_details)
		this.includeImpact(impact)
		return impact
	
	#---------------------------------------------------------------------------#
	# Convenince method to create an impact and set the primary values and return
	# the impact so that the secondary values may be set.
	def addDerivedImpact(this, derived_from, type, key, details, extra_details=None):
		this.debugPrint('ImpactsTracker.addDerivedImpact( type key ... )')
		impact = Impact()
		impact.setImpact(type, key, details, extra_details)
		impact.setDerived(derived_from)
		this.includeDerivedImpact(impact)
		return impact
	
	#---------------------------------------------------------------------------#
	def includeImpact(this, impact):
		this.debugPrint('ImpactsTracker.includeImpact()')
		
		if (not isinstance(impact,Impact)):
			raise RealtimeAppBuilderExceptions.BuildError(
					"\"" + str(impact) + "\" is not a "
					"valid Impact class. An Impact class was expected.")
			
		key = impact.key
		if (key is None):
			raise RealtimeAppBuilderExceptions.BuildError(
					"Primary key is not defined for impact. Key was expected for \"" + str(impact) + "\"")
		
		type = impact.type
		if (type is None):
			raise RealtimeAppBuilderExceptions.BuildError(
					"Primary type is not defined for impact. Type was expected for key \"" + str(key) + "\"")
			
		if (not this.impacts.has_key(type)):
			this.impacts[type] = {}
		if (not this.impacts[type].has_key(key)):
			this.impacts[type][key] = []
		this.impacts[type][key].append(impact)
	
	#---------------------------------------------------------------------------#
	def includeDerivedImpact(this, impact):
		this.debugPrint('ImpactsTracker.includeDerivedImpact()')
		
		if (not isinstance(impact,Impact)):
			raise RealtimeAppBuilderExceptions.BuildError(
					"\"" + str(impact) + "\" is not a "
					"valid Impact class. An Impact class was expected.")
			
		key = impact.key
		if (key is None):
			raise RealtimeAppBuilderExceptions.BuildError(
					"Primary key is not defined for impact. Key was expected for \"" + str(impact) + "\"")
		
		type = impact.type
		if (type is None):
			raise RealtimeAppBuilderExceptions.BuildError(
					"Primary type is not defined for impact. Type was expected for key \"" + str(key) + "\"")
			
		if (not this.derived_impacts.has_key(type)):
			this.derived_impacts[type] = {}
		if (not this.derived_impacts[type].has_key(key)):
			this.derived_impacts[type][key] = []
		this.derived_impacts[type][key].append(impact)
	
	#---------------------------------------------------------------------------#
	def getImpactsByType(this, type):
		if (not this.impacts.has_key(type)):
			return {}
		# We only care about the first element, duplicates are ignored
		return this.impacts[type]
	
	#---------------------------------------------------------------------------#
	# Returns True if this impact tracker has any impacts of the specified type,
	# False otherwise.
	def hasImpactsOfType(this, type):
		impacts = this.getImpactsByType(type)
		return (len(impacts) > 0)
	
	#---------------------------------------------------------------------------#
	def getImpactByTypeAndKey(this, type, key):
		if (not this.impacts.has_key(type)):
			return None
		if (not this.impacts[type].has_key(key)):
			return None
		# We only care about the first element, duplicates are ignored
		return this.impacts[type][key][0]
	
	#---------------------------------------------------------------------------#
	def sortKeys(this):
		this.debugPrint('ImpactsTracker.sortKeys()')
		for keys in this.impacts.values():
			if (len(keys) > 0):
					keys.keys().sort()
		for keys in this.derived_impacts.values():
			if (len(keys) > 0):
					keys.keys().sort()	
	
	#---------------------------------------------------------------------------#
	# Return a list of all impacts in this impact tracker
	def getAllImpacts(this):
		result = []
		for keys in this.impacts.values():
			for impacts in keys.values():
				for impact in impacts:
					result.append(impact)
		return result
	
	#---------------------------------------------------------------------------#
	# Return a list of all impacts in this impact tracker
	def getAllDerivedImpacts(this):
		result = []
		for keys in this.derived_impacts.values():
			for impacts in keys.values():
				for impact in impacts:
					result.append(impact)
		return result
				
	#---------------------------------------------------------------------------#
	# Assume that if the key exists, the impact exists.
	def hasImpacts(this):
		found = False
		for keys in this.impacts.values():
			if (len(keys) > 0):
					found = True
					break
		for keys in this.derived_impacts.values():
			if (len(keys) > 0):
					found = True
					break
		return found
	
	#---------------------------------------------------------------------------#
	# Adds all impacts found in impacts parameter into this impact tracker. Note 
	# that copies are not made since we don't ever change any values.
	def addAllImpacts(this, impacts_tracker):
		this.debugPrint('ImpactsTracker.addAllImpacts()')
		for impact in impacts_tracker.getAllImpacts():
			this.includeImpact(impact)
		for derived_impact in impacts_tracker.getAllDerivedImpacts():
			this.includeDerivedImpact(derived_impact)
		this.sortKeys()
	
	#---------------------------------------------------------------------------#
	# Returns a set of the different extra details used (ignoring Nones). this
	# is mainly used for datasources.
	def getDatasourcesFromExtraDetails(this, type):
		#Assume datasource is placed in first position in extra details tuple
		results = sets.Set()
		impacts = this.getImpactsByType(type)
		for impact_list in impacts.values():
			impact = impact_list[0]
			datasource = impact.extra_details[0]
			if (datasource not in results):
				results.add(datasource)
		return results
	
	#---------------------------------------------------------------------------#
	# Concatenates type and key together and returns it as a single reference key
	def getRefKey(this, type, key):
		return str(type) + '->' + str(key)
	
	#---------------------------------------------------------------------------#
	# This is used to create a reference key 
	# These must return unique names for each type so that the same key may be
	# used in different types (unlikely but could happen).
	def getRefKeyListForDepCheck(this):
		this.debugPrint('ImpactsTracker.getRefKeyListForDepCheck()')
		result = []
		for type,keys in this.impacts.iteritems():
			for key,impacts in keys.iteritems():
				impact = impacts[0] # We only care about the first element, duplicates are ignored
				if (not impact.ignore_dep_check): # Ignore the impact if its ignore flag is set
					result.append(this.getRefKey(type,key));
		for type,keys in this.derived_impacts.iteritems():
			for key,impacts in keys.iteritems():
				impact = impacts[0] # We only care about the first element, duplicates are ignored
				if (not impact.ignore_dep_check): # Ignore the impact if its ignore flag is set
					result.append(this.getRefKey(type,key));
		result.sort()
		return result
		
	#---------------------------------------------------------------------------#
	# Returns a list of reference keys for which there are more than one entry
	# Currently does not check the derived values since they are, by definition,
	# created automatically and do not create collisions.
	def getDuplicates(this):
		this.debugPrint('ImpactsTracker.getDuplicates()')
		result = []
		for type,keys in this.impacts.iteritems():
			for key,impacts in keys.iteritems():
				if len(impacts) > 1:
					result.append(this.getRefKey(type,key))
		return result
	
	#---------------------------------------------------------------------------#
	# Finds "Missing" items.
	# Returns a list of tuples that contain reference keys of impacts that are 
	# in the impacts parameter but not in this impact tracker.
	# The first item in the tuple contains the primary key, the second contains
	# where the derived key if it has one.
	def getNotContainsList(this, impacts_tracker):
		this.debugPrint('ImpactsTracker.getNotContainsList()')
		result = []
		for type,keys in impacts_tracker.impacts.iteritems():
			for key,impacts in keys.iteritems():
				if (this.impacts.has_key(type) and this.impacts[type].has_key(key)):
					continue
				if (this.derived_impacts.has_key(type) and this.derived_impacts[type].has_key(key)):
					continue
				impact = impacts[0] #ignore duplicates
				if (impact.ignore_missing_check):
					continue
				result.append((this.getRefKey(type,key),None))
		
		for type,keys in impacts_tracker.derived_impacts.iteritems():
			for key,impacts in keys.iteritems():
				if (this.impacts.has_key(type) and this.impacts[type].has_key(key)):
					continue
				if (this.derived_impacts.has_key(type) and this.derived_impacts[type].has_key(key)):
					continue
				impact = impacts[0] #ignore duplicates
				if (impact.ignore_missing_check):
					continue
				derived_from = impact.derived_from
				result.append((this.getRefKey(derived_from.type,derived_from.key),this.getRefKey(type,key)))

		result.sort()
		return result
		
	#---------------------------------------------------------------------------#
	def printKeyLists(this):
		seen_derived = []
		print ''
		
		for type,keys in this.impacts.iteritems():
			print ''
			print '---- '+ str(type) +' ----'
			for key in keys.keys():
				print key
			if len(keys) == 0:
				print '<NONE!>'
			if this.derived_impacts.has_key(type):
				derived_keys = this.derived_impacts[type]
				seen_derived.append(type)
				if (len(derived_keys) > 0):
					print ' - Derived - '
					for key,impacts in derived_keys.iteritems():
						impact = impacts[0]
						print key 
						if (impact.is_derived):
							derived_from = impact.derived_from
							print '\tderived from ' + this.getRefKey(derived_from.type,derived_from.key)

		for type,derived_keys in this.derived_impacts.iteritems():
			if (type in seen_derived):
				continue
			print ''
			print '---- '+ str(type) +' ----'
			print ' - Derived - '
			for key,impacts in derived_keys.iteritems():
				impact = impacts[0]
				print key
				if (impact.is_derived):
					derived_from = impact.derived_from
					print '\tderived from ' + this.getRefKey(derived_from.type,derived_from.key)
			if len(derived_keys) == 0:
				print '<NONE!>'
			
		print ''	
		print ''
					
#==============================================================================#
# Impact 
#==============================================================================#
# Keeps track of the information in the impacts
# Each impact has a primary_type related to where the impact was generated 
#	e.g. EVENTS
# Each impact has a primary_key which uniquely identifies that impact in that
#	type. e.g. SampleNetworkEnabledEvent
class Impact:

	def __init__(this, debugmode=False):
		this.debug = debugmode
		this.is_derived = False
		this.derived_from = None
		this.ignore_dep_check = False
		this.ignore_missing_check = False
		this.condition_list = None

	#---------------------------------------------------------------------------#
	def debugPrint(this, msg):
		if this.debug:
			print msg
			
	#---------------------------------------------------------------------------#
	# Sets the main information of the impact
	# type - where this impact was found and what it most likely relates to
	# key - a unique way of describing that type, usually the destination path and file name
	# details - the object that can be used to insert this impact
	# 	into a file at the location dictated by the impact type.
	# extra_details - useful extra information required by the impact type, usually a datasource. 
	def setImpact(this, type, key, details, extra_details=None):
		this.debugPrint('Impact.setImpact()  ' + str(type) + ' | ' + str(key) + ' | ' + str(details) + ' | ' + str(extra_details))
		this.type = type
		this.key = key
		this.details = details
		this.extra_details = extra_details
	
	#---------------------------------------------------------------------------#
	# Assumes the derived from impact is placed into the derived_from parameter.
	# If None is used, the impact will not be able to report correctly.
	def setDerived(this, derived_from):
		this.is_derived = True
		this.derived_from = derived_from
		
	#---------------------------------------------------------------------------#
	# Keeps track of conditions for specific impact.
	def setConditions(this, condition_list):
		this.condition_list = condition_list
	
	#---------------------------------------------------------------------------#
	def setIgnoreForDependencyCheck(this, ignore=True):
		this.ignore_dep_check = ignore
	
	#---------------------------------------------------------------------------#
	def setIgnoreForMissingCheck(this, ignore=True):
		this.ignore_missing_check = ignore

#==============================================================================#
# BaseBuildFilePrinter 
#==============================================================================#
# Generic print-to-file class.
# If the target file is set to None, everything printed will be printed to stdout
# instead. if debugmode is on (True) and a file is specified, it will print to both.
class BaseBuildFilePrinter:
	
	def __init__(this, debugmode=False):
		this.sh = Shell.Shell(False)
		this.debug = debugmode
		this.tab_nr = 0
		this.saved_tab_nr = 0
		this.target_file = this.sh.joinPaths('.','patch_build.py')
		this.file = None
	
	#---------------------------------------------------------------------------#
	def debugPrint(this, msg):
		if this.debug:
			print msg
			
	#---------------------------------------------------------------------------#
	# Override the default target file. Also if set to None, text will only output
	# to normal output even if debug is not on.
	def setTargetFile(this,target_file):
		this.target_file = target_file
	
	#---------------------------------------------------------------------------#
	def openFile(this):
		if this.target_file is not None:
			this.file = open(this.target_file,'w')

	#---------------------------------------------------------------------------#
	def closeFile(this):
		if this.file is not None:
			this.file.close()
			this.file = None

	#---------------------------------------------------------------------------#
	def printMsg(this, msg):
		result = ''
		for _ in range(this.tab_nr):
			result += '\t'
		result += msg
		if this.file is not None:
			this.debugPrint(result)
			this.file.write(result + '\n')
		else:
			print result
			
	#---------------------------------------------------------------------------#
	def printComment(this, msg):
		this.printMsg("# " + msg)	
	
	#---------------------------------------------------------------------------#
	def getWarningMsg(this, msg):
		return '--> Warning: '+ msg
		
	#---------------------------------------------------------------------------#
	def printWarning(this, msg):
		temp_tab_nr = this.tab_nr
		this.tab_nr = 0
		this.printMsg(this.getWarningMsg(msg))
		this.tab_nr = temp_tab_nr
	
	#---------------------------------------------------------------------------#
	# Recursively prints the structure provided in the correct format. Note that
	# no checking is otherwise done on this structure other than printing it.
	def printStructure(this, struct): 
		if type(struct) is types.DictType:
			this.startDictionary()
			for key,values in struct.iteritems():
				if this.isMultiLiner(values):
					this.printMsg(this.getQuotedString(key, start_dict=True))
					this.printStructure(values)
				else:	
					this.printMsg(this.getDictionaryString(key, values))
			this.endDictionary()
		elif type(struct) is types.TupleType:
			if (len(struct) == 2 and 
				not (type(struct[1]) is types.DictType or
				type(struct[1]) is types.TupleType or
				type(struct[1]) is types.ListType)):
				this.printMsg(this.get2TupleString(struct[0], struct[1]))
			else:
				this.startTuple()
				for item in struct:
					this.printStructure(item)
				this.endTuple()
		elif type(struct) is types.ListType:
			this.startList()
			for item in struct:
				this.printStructure(item)
			this.endList()
		else:
			this.printMsg(this.getQuotedString(struct,True))
	
	#---------------------------------------------------------------------------#
	def isMultiLiner(this, struct):
		return ((type(struct) is types.TupleType and len(struct) > 2) or
			(type(struct) is types.ListType) or
			(type(struct) is types.DictionaryType))
			
	#---------------------------------------------------------------------------#
	def getQuotedString(this, msg, add_comma=False, start_dict=False):
		result = None
		if type(msg) is types.BooleanType:
			result = str(msg)
		else:
			result = '"'+str(msg)+'"'
		result = string.replace(result,'\\','\\\\')
		if add_comma:
			result += ','
		elif start_dict:
			result += ' : \\'
		return result
	
	#---------------------------------------------------------------------------#
	def getDictionaryString(this, key, value, add_comma=True):
		result = None
		if type(value) is types.ListType:
			result = this.getQuotedString(key) + ' : ['
			if len(value) > 0:
				result += this.getQuotedString(value[0])
				for item in value[1:]:
					result += ', ' + this.getQuotedString(item)
			result += ']'
		else:
			result = this.getQuotedString(key) + ' : ' + this.getQuotedString(value)
		if add_comma:
			result += ','
		return result
		
	#---------------------------------------------------------------------------#
	def getPatchConfigDictionaryString(this, key, value, add_comma=True):
		result = this.getQuotedString(key)
		
		size = len(result) + this.tab_nr*3 # Taking extra tabbing into account
		total = (size / 3) * 3
		while total < 36: # 12 * 3
			result+='\t'
			total += 3
		
		if type(value) is types.ListType:
			result +=  ': ['
			if len(value) > 0:
				result += this.getQuotedString(value[0])
				for item in value[1:]:
					result += ', ' + this.getQuotedString(item)
			result += ']'
		else:
			result += ': ' + this.getQuotedString(value)
		if add_comma:
			result += ','
		return result
	
	#---------------------------------------------------------------------------#
	def get2TupleString(this, item1, item2, add_comma=True, no_quote=False):
		result = '(' +this.getQuotedString(item1) + ', ' 
		if type(item2) is types.StringType and not no_quote:
			result += this.getQuotedString(item2)
		else:
			result += str(item2)
		result += ')'
		if add_comma:
			result += ','
		return result
	#---------------------------------------------------------------------------#
	# Increase the tabbing for the current printing lines
	def incTab(this):
		this.tab_nr += 1
	
	#---------------------------------------------------------------------------#
	# Decrease the tabbing for the current printing lines
	def decTab(this):
		this.tab_nr -= 1
		if this.tab_nr < 0:
			this.tab_nr = 0
			
	#---------------------------------------------------------------------------#
	# Save the tabbing value for later loading
	def saveTab(this):
		this.saved_tab_nr = this.tab_nr
	
	#---------------------------------------------------------------------------#
	# Set the current tabbing value
	def setTab(this,new_tab_nr):
		this.tab_nr = new_tab_nr
		
	#---------------------------------------------------------------------------#
	# Loads the tabbing value
	def loadTab(this):
		this.tab_nr = this.saved_tab_nr
	
	#---------------------------------------------------------------------------#
	def startDictionary(this):
		this.printMsg('{')
		this.incTab()
	
	#---------------------------------------------------------------------------#
	def endDictionary(this, with_comma=True):
		this.decTab()
		msg = '}'
		if with_comma:
			msg += ','
		this.printMsg(msg)
	
	#---------------------------------------------------------------------------#
	def startList(this):
		this.printMsg('[')
		this.incTab()
	
	#---------------------------------------------------------------------------#
	def endList(this, with_comma=True):
		this.decTab()
		msg = ']'
		if with_comma:
			msg += ','
		this.printMsg(msg)
	
	#---------------------------------------------------------------------------#
	def startTuple(this):
		this.printMsg('(')
		this.incTab()
	
	#---------------------------------------------------------------------------#
	def endTuple(this, with_comma=True):
		this.decTab()
		msg = ')'
		if with_comma:
			msg += ','
		this.printMsg(msg)
		
	#---------------------------------------------------------------------------#
	def addMainBanner(this, msg):
		this.addBanner(msg,'=')
		
	#---------------------------------------------------------------------------#
	def addBanner(this, msg, token='-'):
		this.saveTab()
		this.setTab(0)
		this.printMsg("")
		this.printMsg("#" + token * 78 + "#")
		this.printComment(msg)
		this.printMsg("#" + token * 78 + "#")
		this.printMsg("")
		this.loadTab()
	
	#---------------------------------------------------------------------------#
	# Each entry in msg should be no more than 77 characters
	def addNote(this, msg_list):
		this.saveTab()
		this.setTab(0)
		this.printMsg("")
		this.printMsg("#" + "-" * 78 + "#")
		this.printComment("NOTE:")
		for msg in msg_list:
			this.printMsg("#  " + msg)
		this.printMsg("#" + "-" * 78 + "#")
		this.printMsg("")
		this.loadTab()

#==============================================================================#
# RealtimeAppPatchFilePrinter 
#==============================================================================#
class RealtimeAppPatchFilePrinter(BaseBuildFilePrinter):
	
	def __init__(this, debugmode=False):
		BaseBuildFilePrinter.__init__(this, debugmode)
		this.patch_list = None
		this.impacted_objs_cached_dict = None
		this.NO_CONDITION = '___None___'
		this.readable_name = {
										ImpactsTracker.CONSOLES : "Dephi Consoles created or replaced",
										ImpactsTracker.PATCH_DOCUMENTATION : "Documentation (in doc directory) updated",
										ImpactsTracker.STORED_PROCEDURE : "Stored procedures created or replaced",
										ImpactsTracker.DATABASE_FUNCTION : "Database Functions created or replaced",
										ImpactsTracker.EVENTS : "Events created or replaced",
									}
	
	#---------------------------------------------------------------------------#
	# This should be called before attempting to construct the patch file.
	def setPatchInfo(this, patch_list, impacted_objs_cached_dict):
		this.patch_list = patch_list
		this.impacted_objs_cached_dict = impacted_objs_cached_dict
	
	#---------------------------------------------------------------------------#
	# Constructs the Patch file
	def buildPatchFile(this):
		if this.patch_list is None or this.impacted_objs_cached_dict is None:
			raise Exception("Could not start making patch file since patch"+
								" information is not provided. Use setPatchInfo before"+
								" calling this.")
		this.openFile()
		this.addHeader()
		this.addBody()
		this.addFooter()
		this.closeFile()
	
	#---------------------------------------------------------------------------#
	def addBody(this):
		this.addPatchConfig()
		this.addDatabaseConfig()
		this.addContentConfig()
		this.addDatabaseFunctionsConfig()
		this.addStoredProceduresConfig()
		this.addEventsConfig()
		this.addConsolesConfig()
		this.addPatchDocumentationConfig()
		this.addInstallConfig()
		this.addUninstallConfig()
		this.addDependenciesConfig()
		this.addAffectedComponentsConfig()
		this.addAffectedServicesConfig()
	
	#---------------------------------------------------------------------------#
	def addPatchConfig(this):
		# This should never be empty, so always create it.
		this.startConfig("Patch")
		this.incTab()
		this.startDictionary()
		this.handlePatch()
		this.endDictionary(False)
		this.decTab()
	
	#---------------------------------------------------------------------------#
	def addDatabaseConfig(this):
		if this.isEntryEmpty("Database"):
			return
		this.startConfig("Database")
		this.incTab()
		this.handleDatabase()
		this.decTab()
	
	#---------------------------------------------------------------------------#
	def addContentConfig(this):
		if this.isEntryEmpty("Content"):
			return
		this.startConfig("Content")
		this.incTab()
		this.startList()
		this.handleFilesToContentConfig(ImpactsTracker.CONTENT_CLASSFILES)
		this.handleFilesToContentConfig(ImpactsTracker.CONTENT_FILES)
		this.handleSqlToContentConfig(ImpactsTracker.CONTENT_SQL)
		this.handleOtherContentConfig([ImpactsTracker.CONTENT_CLASSFILES,
													ImpactsTracker.CONTENT_FILES,
													ImpactsTracker.CONTENT_SQL])
		this.endList(False)
		this.decTab()
		
	#---------------------------------------------------------------------------#
	def addDatabaseFunctionsConfig(this):
		this.handleProceduresAndFunctions(ImpactsTracker.DATABASE_FUNCTION)
	
	#---------------------------------------------------------------------------#
	def addStoredProceduresConfig(this):
		this.handleProceduresAndFunctions(ImpactsTracker.STORED_PROCEDURE)
	
	#---------------------------------------------------------------------------#
	def addEventsConfig(this):
		this.handleEventsConsolesAndDocs(ImpactsTracker.EVENTS)
	
	#---------------------------------------------------------------------------#
	def addConsolesConfig(this):
		this.handleEventsConsolesAndDocs(ImpactsTracker.CONSOLES)
	
	#---------------------------------------------------------------------------#
	def addPatchDocumentationConfig(this):
		this.handleEventsConsolesAndDocs(ImpactsTracker.PATCH_DOCUMENTATION)
	
	#---------------------------------------------------------------------------#
	def addInstallConfig(this):
		if this.isEntryEmpty("Install"):
			return
		this.startConfig("Install")
		this.incTab()
		this.handleOtherComplexConfig("Install")
		this.decTab()
	
	#---------------------------------------------------------------------------#
	def addUninstallConfig(this):
		if this.isEntryEmpty("Uninstall"):
			return
		this.startConfig("Uninstall")
		this.incTab()
		this.handleOtherComplexConfig("Uninstall")
		this.decTab()
	
	#---------------------------------------------------------------------------#
	def addDependenciesConfig(this):
		if this.isEntryEmpty("Dependencies"):
			return
		this.startConfig("Dependencies")
		this.incTab()
		this.handleDependenciesConfig("Dependencies")
		this.decTab()
	
	#---------------------------------------------------------------------------#
	def addAffectedComponentsConfig(this):
		if this.isEntryEmpty("AffectedComponents"):
			return
		this.startConfig("AffectedComponents")
		this.incTab()
		this.handleSimpleListConfig("AffectedComponents")
		this.decTab()
	
	#---------------------------------------------------------------------------#
	def addAffectedServicesConfig(this):
		if this.isEntryEmpty("AffectedServices"):
			return
		this.startConfig("AffectedServices")
		this.incTab()
		this.handleSimpleListConfig("AffectedServices")
		this.decTab()
		
	#---------------------------------------------------------------------------#
	# simply spin through patch contents and print them, if a same key with same value 
	# exists don't print it. If same key with different value exists print it commented.
	# finally, a key that is in the show_only_once list, will be shown only once.
	def handlePatch(this):
		key_order = ["Number","Application"] # keys appear in this order followed by the rest in alphabetical order.
		key_order.reverse()
		show_only_once = ["Number","PatchesSuperseded","AppVersion"]
		used_items_dict = {}
		
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			patch_config = impact_tracker.getConfigItem("Patch")
			empty = True
			
			# Order the keys how we want them
			keys = patch_config.keys()
			if ("PatchesSuperseded" not in keys):
				keys.insert(0,"PatchesSuperseded")
				
			if ("BuildNumber" in keys):
				keys.remove("BuildNumber")
				
			keys.sort()
			for item in key_order:
				if (item in keys):
					keys.remove(item)
					keys.insert(0,item)
			
			for key in keys:
				if used_items_dict.has_key(key) and key in show_only_once:
					continue
				if (key == "PatchesSuperseded"):
					values = this.getPrintablePatchList(this.patch_list[1:])
				else:
					values = patch_config[key]
				msg = this.getPatchConfigDictionaryString(key,values)
				if not used_items_dict.has_key(key):
					if empty:
						this.printComment(this.getPatchString(patch_num))
						empty = False
					this.printMsg(msg)
					used_items_dict[key] = values
				elif (used_items_dict[key] == values):
					pass # We do nothing here
				else:
					if empty:
						this.printComment(this.getPatchString(patch_num))
						empty = False
					this.printComment(msg)
	
	#---------------------------------------------------------------------------#
	def handleDatabase(this):
		# Build up a database structure
		# datasource->key->patch_nr->tuple
		database_dict = {}
		
		recurse_type_dict = \
		{
			0: "RealtimeAppBuilder.INCLUDE_NO_RECURSE",
			1: "RealtimeAppBuilder.INCLUDE_RECURSE",
			2: "RealtimeAppBuilder.EXCLUDE_NO_RECURSE",
			3: "RealtimeAppBuilder.EXCLUDE_RECURSE",
		}
		
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			db_config = impact_tracker.getConfigItem("Database")
			# default to realtime datasource
			if (type(db_config) is types.DictionaryType):
				db_config = [("realtime", db_config)]
			if (db_config is None or len(db_config) == 0):
				continue
			for tuple in db_config:
				datasource = tuple[0]
				data = tuple[1]
				for key,values in data.iteritems():
					if not database_dict.has_key(datasource):
						database_dict[datasource] = {}
					if not database_dict[datasource].has_key(key):
						database_dict[datasource][key] = {}
					if not database_dict[datasource][key].has_key(patch_num):
						database_dict[datasource][key][patch_num] = []
					database_dict[datasource][key][patch_num].append(values)

		if (len(database_dict) == 0):
			return
		
		skip_list = (datasource == 'realtime' and len(database_dict) == 1)
		
		for datasource,outer_values in database_dict.iteritems():
			if (not skip_list):
				this.startList()
				this.printMsg('('+this.getQuotedString(datasource,True)) # starts tuple
				this.incTab()
			this.startDictionary()
		
			for key,mid_values in outer_values.iteritems():
				used_items_set = sets.Set()
				this.printMsg(this.getQuotedString(key, start_dict=True))
				empty = True
				patch_numbers = mid_values.keys()
				patch_numbers.sort()
				patch_numbers.reverse()
				if key == "SourceDirs":
					this.startList()
				for patch_nr in patch_numbers:
					values = mid_values[patch_nr]
					values_name = str(values) # values is a list of tuples
					if not values_name in used_items_set:
						used_items_set.add(values_name)
						for item in values: # unpack the list created above
							if empty:
								this.printComment(this.getPatchString(patch_nr))
								empty = False
							if key == "SourceDirs":
								for tuple in item:
									name = tuple[0]
									recurse = tuple[1]
									this.printMsg(this.get2TupleString(name,recurse_type_dict[recurse],no_quote=True))
							else:
								this.printStructure(item)
				if key == "SourceDirs":
					this.endList()
				
			if (not skip_list):
				this.endDictionary()
				this.endTuple()
				this.endList(False)
			else:
				this.endDictionary(False)

	#---------------------------------------------------------------------------#
	# Handle Contents' ClassFiles and Contents' Files
	def handleFilesToContentConfig(this, type):
		#--- First check if there are any ClassFiles/Files to add
		if not this.hasAnyImpactsOfType(type):
			return
		
		# Build up dictionaries also containing conditions
		# Here the key value is a unique identifier for each value
		key_patch_condition_dict = {} # condition_key -> patch_num -> value_key -> value
		condition_dict = {} # condition_key -> conditions
		
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			for key in impact_tracker.getImpactsByType(type).keys():
				impact = impact_tracker.getImpactByTypeAndKey(type,key)
				if impact is None:
					continue
				conditions = impact.condition_list
				value = impact.details
				
				if conditions is not None:
					condition_key = str(conditions)
					condition_dict[condition_key] = conditions
				else:
					condition_key = this.NO_CONDITION
					
				if not key_patch_condition_dict.has_key(condition_key):
					key_patch_condition_dict[condition_key] = {}
				if not key_patch_condition_dict[condition_key].has_key(patch_num):
					key_patch_condition_dict[condition_key][patch_num] = {}
				if not key_patch_condition_dict[condition_key][patch_num].has_key(key):
					key_patch_condition_dict[condition_key][patch_num][key] = value
					
		#--- Print the Classfiles/Files
		previous_used_items = sets.Set()
		current_used_items = sets.Set()
		
		condition_keys = key_patch_condition_dict.keys()
		if (key_patch_condition_dict.has_key(this.NO_CONDITION)):
			condition_keys.remove(this.NO_CONDITION)
			condition_keys.insert(0,this.NO_CONDITION)
			
		for condition_key in condition_keys:
			patch_values = key_patch_condition_dict[condition_key]
			previous_used_items.update(current_used_items)
			current_used_items = sets.Set()
			
			this.startTuple()
			this.printMsg(this.getQuotedString(type,True))
			if condition_key is not this.NO_CONDITION:
				this.printStructure(condition_dict[condition_key])
			this.startList()
			
			patches = patch_values.keys()
			patches.sort()
			patches.reverse()
			for patch_num in patches:
				empty = True
				sort_and_print_dict = {}
				warning_dict = {}
				for value_key, value in patch_values[patch_num].iteritems():
					if value_key in current_used_items:
						continue
					if empty:
						this.printComment(this.getPatchString(patch_num))
						empty = False
					sort_and_print_dict[value_key] = value
					current_used_items.add(value_key)
					if value_key in previous_used_items:
						warning_dict[value_key] = this.getWarningMsg('Following value exists elsewhere.')
				this.sortAndPrint(sort_and_print_dict,warning_dict,one_liner=True)
			this.endList(False)
			this.endTuple()
	
	#---------------------------------------------------------------------------#
	# Handle Content SQL
	def handleSqlToContentConfig(this, type):
		#--- First check if there are any ClassFiles/Files to add
		if not this.hasAnyImpactsOfType(type):
			return
		
		#--- Build up dictionaries also containing conditions
		# Here the key value is a unique identifier for each value
		key_patch_condition_dict = {} # condition_key -> datasource -> patch_num -> value_key -> value
		condition_dict = {} # condition_key -> conditions
		show_sql_warning = False
		
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			for key in impact_tracker.getImpactsByType(type).keys():
				impact = impact_tracker.getImpactByTypeAndKey(type,key)
				if impact is None:
					continue
				conditions = impact.condition_list
				value = impact.details
				datasource = impact.extra_details[0]
				if conditions is not None:
					condition_key = str(conditions)
					condition_dict[condition_key] = conditions
				else:
					condition_key = this.NO_CONDITION
					
				if not key_patch_condition_dict.has_key(condition_key):
					key_patch_condition_dict[condition_key] = {}
				if not key_patch_condition_dict[condition_key].has_key(datasource):
					key_patch_condition_dict[condition_key][datasource] = {}
				if not key_patch_condition_dict[condition_key][datasource].has_key(patch_num):
					key_patch_condition_dict[condition_key][datasource][patch_num] = {}
				if not key_patch_condition_dict[condition_key][datasource][patch_num].has_key(key):
					key_patch_condition_dict[condition_key][datasource][patch_num][key] = value
				
				if not (key.find('table') > -1 or 
						key.find('procedure') > -1 or 
						key.find('data_upgrade') > -1):
					show_sql_warning = True
				
		previous_used_items = sets.Set()
		current_used_items = sets.Set()
		
		#--- Now generate a (SQL) section for every impacted datasource.
		condition_keys = key_patch_condition_dict.keys()
		if (key_patch_condition_dict.has_key(this.NO_CONDITION)):
			condition_keys.remove(this.NO_CONDITION)
			condition_keys.insert(0,this.NO_CONDITION)
		
		if (show_sql_warning or len(condition_keys) <> 1): # if only 1 condition, its in the correct order. duh.
			this.printWarning("Check that SQL sections are in the correct order.")
		for condition_key in condition_keys:
			for datasource, ds_values in key_patch_condition_dict[condition_key].iteritems():
				previous_used_items.update(current_used_items)
				current_used_items = sets.Set()
				
				this.startTuple()
				this.printMsg(this.getQuotedString(type,True) + this.getQuotedString(datasource,True))
				if condition_key is not this.NO_CONDITION:
					this.printStructure(condition_dict[condition_key])
				this.startList()
				
				patches = ds_values.keys()
				patches.sort()
				patches.reverse()
				for patch_num in patches:
					patch_value = ds_values[patch_num]
					empty = True
					sort_and_print_dict = {}
					warning_dict = {}
					for value_key, value in patch_value.iteritems():
						if value_key in current_used_items:
							continue
						if empty:
							this.printComment(this.getPatchString(patch_num))
							empty = False
						if value[0] == "FILE":
							sort_and_print_dict[value_key] = this.get2TupleString('FILE', value_key, False)
						else:
							sort_and_print_dict[value_key] = str(value)
						current_used_items.add(value_key)
						if value_key in previous_used_items:
							warning_dict[value_key] = this.getWarningMsg('Following value exists elsewhere.')
					this.sqlSortAndPrint(sort_and_print_dict,one_liner=True)
					
				this.endList(False)
				this.endTuple()
	
	#---------------------------------------------------------------------------#
	# Handle Other items in the Content config (e.g. Scripts,Registry etc. but 
	# not Classfiles, Files or SQL)
	def handleOtherContentConfig(this, ignore_types):
	
		# Build up dictionaries to handle printing to file
		# Here the key is the content name (e.g. "Scripts")
		key_patch_condition_dict = {} # key -> condition_key -> patch_num -> values_list
		condition_dict = {} # key -> condition_key -> conditions
		
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			content_config = impact_tracker.getConfigItem("Content")
			if (content_config is None):
				continue
			for tuple in content_config:
				key = tuple[0]
				conditions = None
				if (len(tuple) == 2):
					values_list = tuple[1]
				else:
					conditions = tuple[1]
					values_list = tuple[2]
				if key in ignore_types:
					continue
				if conditions is None:
					condition_key = this.NO_CONDITION
				else:
					condition_key = str(conditions)
					if not condition_dict.has_key(key):
						condition_dict[key] = {}
					condition_dict[key][condition_key] = conditions
				if not key_patch_condition_dict.has_key(key):
					key_patch_condition_dict[key] = {}
				if not key_patch_condition_dict[key].has_key(condition_key):
					key_patch_condition_dict[key][condition_key] = {}
				if not key_patch_condition_dict[key][condition_key].has_key(patch_num):
					key_patch_condition_dict[key][condition_key][patch_num] = []
				key_patch_condition_dict[key][condition_key][patch_num].append(values_list)
				
		# Start printing to file. key = type.
		for key in key_patch_condition_dict.keys():
			previous_used_items = sets.Set()
			current_used_items = sets.Set()
			
			condition_keys = []
			if condition_dict.has_key(key):
				condition_keys = condition_dict[key].keys()
				if key_patch_condition_dict[key].has_key(this.NO_CONDITION):
					condition_keys.remove(this.NO_CONDITION)
					condition_keys.insert(0,this.NO_CONDITION)
			
			for condition_key in condition_keys:
			
				previous_used_items.update(current_used_items)
				current_used_items = sets.Set()
			
				this.startTuple()
				this.printMsg(this.getQuotedString(key,True))
				if condition_key is not this.NO_CONDITION:
					this.printStructure(condition_dict[key][condition_key])
				this.startList()
				
				patch_values = key_patch_condition_dict[key][condition_key]
				patches = patch_values.keys()
				patches.sort()
				patches.reverse()
				for patch_num in patches:
					big_list = patch_values[patch_num]
					empty = True
					sort_and_print_dict = {}
					warning_dict = {}
					for values_list in big_list:
						for value in values_list:
							value_name = str(value)
							if value_name in current_used_items:
								continue
							if empty:
								this.printComment(this.getPatchString(patch_num))
								empty = False
							sort_and_print_dict[value_name] = value
							current_used_items.add(value_name)
							if value_name in previous_used_items:
								warning_dict[value_name] = this.getWarningMsg('Following value exists elsewhere.')
					if key == ImpactsTracker.CONTENT_FILES:
						this.sortAndPrint(sort_and_print_dict,warning_dict,one_liner=True)
					else:
						this.sortAndPrint(sort_and_print_dict,warning_dict)
				this.endList()
				this.endTuple()
				
	#---------------------------------------------------------------------------#
	# Handle Stored Procedures and Database Functions
	def handleProceduresAndFunctions(this,type):
	
		key_patch_dict = {} # datasource -> patch_num -> platform_type -> proc/func_name_list
		
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			for key in impact_tracker.getImpactsByType(type).keys():
				impact = impact_tracker.getImpactByTypeAndKey(type,key)
				if impact is None:
					continue
				datasource = impact.extra_details[0]
				platform_type = impact.extra_details[1]
				item_name = impact.extra_details[2]
				
				if not key_patch_dict.has_key(datasource):
					key_patch_dict[datasource] = {}
				if not key_patch_dict[datasource].has_key(patch_num):
					key_patch_dict[datasource][patch_num] = {}
				if not key_patch_dict[datasource][patch_num].has_key(platform_type):
					key_patch_dict[datasource][patch_num][platform_type] = []
				key_patch_dict[datasource][patch_num][platform_type].append(item_name)
	
		previous_used_items = sets.Set()
		platform_dict = {}
	
		# If there are no impacted datasources, we are done here.
		if len(key_patch_dict) <= 0:
			return
		
		this.startConfig(type)
		this.incTab()
		this.startList()
		#---Now generate a (stored procedure/database function) section for every impacted datasource.
		for datasource_name in key_patch_dict.keys():
			this.startTuple()
			this.printMsg(this.getQuotedString(datasource_name, True))
			this.startList()
			
			patches = key_patch_dict[datasource_name].keys()
			patches.sort()
			patches.reverse()
			
			for patch_num in patches:
				empty = True
				sort_and_print_dict = {}
				warning_dict = {}
				for platform_type, item_names in key_patch_dict[datasource_name][patch_num].iteritems():
					for item_name in item_names:
						key = datasource_name+'.'+platform_type+'.'+item_name
						plat_key = datasource_name+'.'+item_name
						if (key in previous_used_items):
							continue
						if empty:
							this.printComment(this.getPatchString(patch_num))
							empty = False
						print_str = None
						if platform_type == RealtimeAppBuilder.DB_PLATFORM_TSQL_ONLY:
							print_str = this.get2TupleString(item_name, 'RealtimeAppBuilder.DB_PLATFORM_TSQL_ONLY', False)
						elif platform_type == RealtimeAppBuilder.DB_PLATFORM_DB2_ONLY:
							print_str = this.get2TupleString(item_name, + 'RealtimeAppBuilder.DB_PLATFORM_DB2_ONLY', False)
						else:
							print_str = this.getQuotedString(item_name) 
						previous_used_items.add(key)
						sort_and_print_dict[key] = print_str
						if (platform_dict.has_key(plat_key) and platform_dict[plat_key] != platform_type):
								warning_dict[key] = 'Database platforms do not match. Manual update required.'
						else:
							platform_dict[plat_key] = platform_type
				this.sortAndPrint(sort_and_print_dict,warning_dict,one_liner=True)
			this.endList()
			this.endTuple()
		this.endList(False)
		this.decTab()
	
	#---------------------------------------------------------------------------#
	# Handle Events, Consoles, Patch Documentation
	def handleEventsConsolesAndDocs(this, type):
		if (not this.hasAnyImpactsOfType(type)):
			return
		
		this.startConfig(type)
		this.incTab()
		this.startDictionary()
		#---- Handle settings 
		settings = None
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			patch_done = False
			for key in impact_tracker.getImpactsByType(type).keys():
				impact = impact_tracker.getImpactByTypeAndKey(type,key)
				if impact is None:
					continue
				if (settings is None):
					settings = impact.extra_details
				elif (not patch_done):
					this.compareSettings(type, settings, impact.extra_details)
					patch_done = True
					
		this.printSettings(type, impact_tracker)
		
		#---- Handle 'included' items
		used_items_dict = sets.Set() #used to ensure items show up only once
		if (type == ImpactsTracker.EVENTS):
			this.printMsg('"EventsIncluded" : \\')
		elif (type == ImpactsTracker.CONSOLES):
			this.printMsg('"ConsolesIncluded" : \\')
		elif (type == ImpactsTracker.PATCH_DOCUMENTATION):
			this.printMsg('"DocsIncluded" : \\')
		this.startList()
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			empty = True
			for key in impact_tracker.getImpactsByType(type).keys():
				impact = impact_tracker.getImpactByTypeAndKey(type,key)
				if (impact is None):
					continue
				if empty:
					this.printComment(this.getPatchString(patch_num))
					empty = False
				if key not in used_items_dict:
					this.printMsg(this.getQuotedString(impact.details,True))
					used_items_dict.add(key)
				else:
					this.printComment(this.getQuotedString(impact.details,True))
		this.endList()
		this.endDictionary(False)
		this.decTab()
		
	#---------------------------------------------------------------------------#
	# For Events, Consoles and Patch Documents:
	# Compares the settings of original_setting and earlier_settings and if 
	# they do not match a warning is shown. original_settings and 
	# earlier_settings are tuples that are defined by their type.
	# Optionally this can be used to update the original settings to include
	# settings from earlier_settings
	def compareSettings(this, type, original_settings, earlier_settings):
		results = {}
		if type == ImpactsTracker.EVENTS:
			if (original_settings[1] != earlier_settings[1]):
				results["EventsPackage"] = (original_settings[1],earlier_settings[1])
			if	(original_settings[2] != earlier_settings[2]):
				results["IncludeDescriptionFiles"] = (original_settings[2],earlier_settings[2])
			if	(original_settings[3] != earlier_settings[3]):
				results["IncludeMessagesDll"] = (original_settings[3],earlier_settings[3])
			if	(original_settings[4] != earlier_settings[4]):
				results["MessagesDllPath"] = (original_settings[4],earlier_settings[4])
		elif (type == ImpactsTracker.CONSOLES):
			if (original_settings[0] != earlier_settings[0]):
				results["ConsolesSource"] = (original_settings[0],earlier_settings[0])
			if	(original_settings[1] != earlier_settings[1]):
				results["ConsolesTarget"] = (original_settings[1],earlier_settings[1])
			if	(original_settings[2] != earlier_settings[2]):
				results["IncludeHelpFile"] = (original_settings[2],earlier_settings[2])
			if (original_settings[3] != earlier_settings[3]):
				results["IncludeExeFile"] = (original_settings[3],earlier_settings[3])
		elif (type == ImpactsTracker.PATCH_DOCUMENTATION):
			if (original_settings[0] != earlier_settings[0]):
				results["DocsSource"] = (original_settings[0],earlier_settings[0])
			if (original_settings[1] != earlier_settings[1]):
				results["DocsTarget"] = (original_settings[1],earlier_settings[1])
		if len(results) > 0:
			this.printWarning('Settings do not match earlier patches settings. Manually change to correct values.')
			for key,tuple in results.iteritems():
				this.printWarning(this.getQuotedString(key) +
									' new:' +
									this.getQuotedString(tuple[0]) +
									' old:' +
									this.getQuotedString(tuple[1]))

	#---------------------------------------------------------------------------#
	# Print Events, Consoles, Docs settings 
	def printSettings(this, type, impact_tracker):
		type_dic = impact_tracker.getConfigItem(type)
		if (type_dic is None):
			return
		for key,value in type_dic.iteritems():
			if (type == ImpactsTracker.EVENTS and
				key == 'EventsIncluded'):
				continue
			elif (type == ImpactsTracker.CONSOLES and
				key == 'ConsolesIncluded'):
				continue
			elif (type == ImpactsTracker.PATCH_DOCUMENTATION and
				key == 'DocsIncluded'):
				continue
			this.printMsg(this.getDictionaryString(key,value))
	
	#---------------------------------------------------------------------------#
	# Each dependency block is appended to the list of previous depencencies if 
	# it has not been written before.
	def handleDependenciesConfig(this,input_type):
		if this.isEntryEmpty(input_type):
			return
		
		found_dep = sets.Set()
		
		this.startList()
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			config_list = impact_tracker.getConfigItem(input_type)
			if (config_list is None or len(config_list) == 0):
				continue
			empty = True
			for dictionary in config_list:
				dic_str = str(dictionary)
				if not dic_str in found_dep:
					found_dep.add(dic_str)
					if empty:
						this.printComment(this.getPatchString(patch_num))
						empty = False
					this.printStructure(dictionary)
				
		this.endList(False)
	
	#---------------------------------------------------------------------------#
	# Handles a list of dictionaries, (e.g. Install/Uninstall) each key in the 
	# dictionary from different patches is rolled up into a single dictionary.  
	# However, if the dependencies key exists, the entire dependency dictionary 
	# of that patch is appended to the end of the list as a new dictionary.
	def handleOtherComplexConfig(this,input_type):
		if this.isEntryEmpty(input_type):
			return
		
		dic_config = {}
		
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			config_list = impact_tracker.getConfigItem(input_type)
			if (config_list is None or len(config_list) == 0):
				continue
			for dictionary in config_list:
				for key, values in dictionary.iteritems():
					if not dic_config.has_key(key):
						dic_config[key] = {}
					if not dic_config[key].has_key(patch_num):
						dic_config[key][patch_num] = []
					dic_config[key][patch_num].append(values)
					
		this.startList()
		this.startDictionary()
		
		for key, outer_values in dic_config.iteritems():
			found_item = sets.Set()
			if key == "Dependencies":
				patches = outer_values.keys()
				patches.sort()
				patches.reverse()
				for patch_num in patches:
					values_list = outer_values[patch_num]
					empty = True
					for values in values_list:
						if str(values) in found_item:
							continue
						found_item.add(str(values))
						if empty:
							this.printComment(this.getPatchString(patch_num))
							empty = False
						this.printMsg(this.getQuotedString(key, start_dict=True))
						this.printStructure(values)
			else:
				patches = outer_values.keys()
				patches.sort()
				patches.reverse()
				no_key = True
				for patch_num in patches:
					values_list = outer_values[patch_num]
					empty = True
					
					for values in values_list:
						at_least_one = False
						if type(values) is types.DictType:
							if no_key:
								this.printMsg(this.getQuotedString(key, start_dict=True))
								no_key = False
								this.startDictionary()
							for key1, val1 in values.iteritems():
								hash = str(key1)+':'+str(val1)
								if hash in found_item:
									continue
								found_item.add(hash)
								at_least_one = True
								if empty:
									this.printComment(this.getPatchString(patch_num))
									empty = False
								if this.isMultiLiner(val1):
									this.printMsg(this.getQuotedString(key1, start_dict=True))
									this.printStructure(val1)
								else:	
									this.printMsg(this.getDictionaryString(key1, val1))
							if at_least_one:
								this.endDictionary()
							
						elif type(values) is types.ListType:
							if no_key:
								this.printMsg(this.getQuotedString(key, start_dict=True))
								no_key = False
								this.startList()
							for item in values:
								if str(item) in found_item:
									continue
								found_item.add(str(item))
								at_least_one = True
								if empty:
									this.printComment(this.getPatchString(patch_num))
									empty = False
								this.printStructure(item)
							if at_least_one:
								this.endList()
							
						else: # assume a patch does not require anything else
							if str(values) in found_item:
								continue
							found_item.add(str(values))
							if empty:
								this.printComment(this.getPatchString(patch_num))
								empty = False
							this.printMsg(this.getDictionaryString(key, values))
						
		this.endDictionary()
		this.endList(False)
		
	#---------------------------------------------------------------------------#
	# Handle Other items that have a list as immediate next item in the config
	def handleSimpleListConfig(this,input_type):
		done_values = sets.Set()
		
		this.startList()
		
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			other_config = impact_tracker.getConfigItem(input_type)
			if (other_config is None):
				continue
				
			empty = True
			if type(other_config) is types.ListType:
				for item in other_config:
					item_name = str(item)
					if item_name not in done_values:
						if empty:
							this.printComment(this.getPatchString(patch_num))
							empty = False
						this.printStructure(item)
						done_values.add(item_name)
			else:
				item_name = str(other_config)
				if item_name not in done_values:
					if empty:
						this.printComment(this.getPatchString(patch_num))
						empty = False
					this.printStructure(other_config)
					done_values.add(item_name)
					
		this.endList(False)
	
	#---------------------------------------------------------------------------#
	# Assumes input is a dictionary of the form sort_by_str -> structure_to_print
	# Additional optional dictionary contains extra information that must be 
	# printed just before the printed structure
	def sortAndPrint(this, dict_to_sort, extra_dict={}, one_liner=False):
		keys = dict_to_sort.keys()
		keys.sort()
		for key in keys:
			if (extra_dict.has_key(key)):
				this.printMsg(extra_dict[key])
			if one_liner:
				this.printMsg(str(dict_to_sort[key]) + ',')
			else:
				this.printStructure(dict_to_sort[key])
				
	#---------------------------------------------------------------------------#
	# order by table, procedure, data_upgrade, followed by the rest
	def sqlSortAndPrint(this, dict_to_sort, extra_dict={}, one_liner=False):
		tables = {}
		procedures = {}
		data_upgrade = {}
		other = {}
		keys = dict_to_sort.keys()
		for key in keys:
			if key.find('table') > -1:
				tables[key] = dict_to_sort[key]
			elif key.find('procedure') > -1:
				procedures[key] = dict_to_sort[key]
			elif key.find('data_upgrade') > -1:
				data_upgrade[key] = dict_to_sort[key]
			else:
				other[key] = dict_to_sort[key]
		
		this.sortAndPrint(tables, extra_dict, one_liner)
		this.sortAndPrint(procedures, extra_dict, one_liner)
		this.sortAndPrint(data_upgrade, extra_dict, one_liner)
		this.sortAndPrint(other, extra_dict, one_liner)
	
	#---------------------------------------------------------------------------#
	def getPrintablePatchList(this,patch_list):
		result = []
		for item in patch_list:
			result.append(this.paddedPatchNum(item))
		return result
		
	#---------------------------------------------------------------------------#
	# Checks all patches if the impact contains any items of the specified type. 
	# e.g. "ClassFiles"
	def hasAnyImpactsOfType(this,type):
		has_impacts = False
		for patch_num in this.patch_list:
			impact_tracker = this.impacted_objs_cached_dict[patch_num]
			if (impact_tracker.hasImpactsOfType(type)):
				has_impacts = True
				break
		return has_impacts
		
	#---------------------------------------------------------------------------#
	# Checks all patches if the original config contains the provided entry. 
	# e.g. "Install"
	def isEntryEmpty(this,entry):
		is_empty = True
		for patch_num in this.patch_list:
				impact_tracker = this.impacted_objs_cached_dict[patch_num]
				config = impact_tracker.getConfigItem(entry)
				if (config is not None):
					is_empty = False
					break
				
		return is_empty
		
	#---------------------------------------------------------------------------#
	def addHeader(this):
		this.saveTab()
		this.setTab(0)
		this.printMsg("import os")
		this.printMsg("import sys")
		this.printMsg("")
		this.printMsg("import RealtimeAppBuilder")
		this.printMsg("import RealtimeAppPatchBuilder")
		this.printMsg("")
		this.printMsg("config = {}")
		this.loadTab()
	
	#---------------------------------------------------------------------------#
	def startConfig(this, config_name):
		this.addBanner(this.getReadableName(config_name))
		this.printMsg('config["'+config_name+'"] = \\')
		
	#---------------------------------------------------------------------------#
	def getReadableName(this, type):
		if this.readable_name.has_key(type):
			return this.readable_name[type]
		return type
		
	#---------------------------------------------------------------------------#
	def addFooter(this):
		this.addMainBanner("Realtime Application Patch Builder")
		this.saveTab()
		this.setTab(0)
		this.printMsg("")
		this.printComment("Get the target and any target arguments that are present")
		this.printMsg("target = RealtimeAppBuilder.getTargetName(sys.argv)")
		this.printMsg("target_args = RealtimeAppBuilder.getTargetArguments(sys.argv)")
		this.printMsg("")
		this.printComment("Build the target project.")
		this.printMsg("RealtimeAppPatchBuilder.RealtimeAppPatchBuilder(config).buildPatch(build_target=target, build_target_args=target_args)")
		this.loadTab()
		
	#---------------------------------------------------------------------------#
	def getPatchString(this, patch_nr):
		return 'Patch ' + this.paddedPatchNum(patch_nr) + ':'
		
	#---------------------------------------------------------------------------#
	def paddedPatchNum(this, patch_nr):
		patchnum_str = str(patch_nr)
		while len(patchnum_str) < 3:
			patchnum_str = '0' + patchnum_str
		return patchnum_str
	
