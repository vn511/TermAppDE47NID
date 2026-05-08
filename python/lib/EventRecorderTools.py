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

import sys
import traceback
import string
import types
import os
import time
import re
import Shell

# Each value contaings [winnt_lang_code,iso_language,iso_country] where:
#
# winnt_lang_code:	The Windows NT numeric language code.
# iso_language:		The two character lowercase ISO language code for 
#							the locale. If this is not provided then the country
#							code is ignored and a default properties file is
#							produced.
# iso_country:			The two character uppercase ISO country code for
#							the locale. If this is not provided then only the 
#							language code is used.
LANGUAGE_MAP = \
	{
		"AFRIKAANS"						:	[0x36,"af",None],
		"ALBANIAN"						:	[0x1c,"sq",None],
		"ARABIC"							:	[0x01,"ar",None],
		"ARMENIAN"						:	[0x2b,"hy",None],
		"ASSAMESE"						:	[0x4d,"as",None],
		"AZERI"							:	[0x2c,"az",None],
		"AZERBAIJANI"					:	[0x2c,"az",None],
		"BASQUE"							:	[0x2d,"eu",None],
		"BENGALI"						:	[0x45,"bn",None],
		"BULGARIAN"						:	[0x02,"bg",None],
		"CATALAN"						:	[0x03,"ca",None],
		"CHINESE"						:	[0x04,"zh",None],
		"SIMPLIFIED CHINESE"			:	[0x04,"zh","CN"],
		"TRADITIONAL CHINESE"		:	[0x04,"zh","TW"],
		"CROATIAN"						:	[0x1a,"hr",None],
		"CZECH"							:	[0x05,"cs",None],
		"DANISH"							:	[0x06,"da",None],
		"DUTCH"							:	[0x13,"nl",None],
		"ENGLISH"						:	[0x09,"en",None],
		"ESTONIAN"						:	[0x25,"et",None],
		"FAROESE"						:	[0x38,"fo",None],		# Alternative spelling
		"FAEROESE"						:	[0x38,"fo",None],
		"FINNISH"						:	[0x0b,"fi",None],
		"FRENCH"							:	[0x0c,"fr",None],
		"GEORGIAN"						:	[0x37,"ka",None],
		"GERMAN"							:	[0x07,"de",None],
		"GREEK"							:	[0x08,"el",None],
		"GUJARATI"						:	[0x47,"gu",None],
		"HEBREW"							:	[0x0d,"yr",None],		# Using the old constant
		"HINDI"							:	[0x39,"hi",None],
		"HUNGARIAN"						:	[0x0e,"hu",None],
		"ICELANDIC"						:	[0x0f,"is",None],
		"INDONESIAN"					:	[0x21,"in",None],		# Using the old constant
		"ITALIAN"						:	[0x10,"it",None],
		"JAPANESE"						:	[0x11,"ja",None],
		"KANNADA"						:	[0x4b,"kn",None],
		"KASHMIRI"						:	[0x60,"ks",None],
		"KAZAK"							:	[0x3f,"kk",None],
		"KAZAKH"							:	[0x3f,"kk",None],		# Alternative spelling
		"KOREAN"							:	[0x12,"ko",None],
		"LATVIAN"						:	[0x26,"lv",None],
		"LETTISH"						:	[0x26,"lv",None],
		"LITHUANIAN"					:	[0x27,"lt",None],
		"MACEDONIAN"					:	[0x2f,"mk",None],
		"MALAY"							:	[0x3e,"ms",None],
		"MALAYALAM"						:	[0x4c,"ml",None],
		"MARATHI"						:	[0x4e,"mr",None],
		"NEPALI"							:	[0x61,"ne",None],
		"NORWEGIAN"						:	[0x14,"no",None],
		"ORIYA"							:	[0x48,"or",None],
		"POLISH"							:	[0x15,"pl",None],
		"PORTUGUESE"					:	[0x16,"pt",None],
		"PUNJABI"						:	[0x46,"pa",None],
		"ROMANIAN"						:	[0x18,"ro",None],
		"RUSSIAN"						:	[0x19,"ru",None],
		"SANSKRIT"						:	[0x4f,"sa",None],
		"SERBIAN"						:	[0x1a,"sr",None],
		"SINDHI"							:	[0x59,"sd",None],
		"SLOVAK"							:	[0x1b,"sk",None],
		"SLOVENIAN"						:	[0x24,"sl",None],
		"SPANISH"						:	[0x0a,"es",None],
		"SWAHILI"						:	[0x41,"sw",None],
		"SWEDISH"						:	[0x1d,"sv",None],
		"TAMIL"							:	[0x49,"ta",None],
		"TATAR"							:	[0x44,"tt",None],
		"TELUGU"							:	[0x4a,"te",None],
		"THAI"							:	[0x1e,"th",None],
		"TURKISH"						:	[0x1f,"tr",None],
		"UKRAINIAN"						:	[0x22,"uk",None],
		"URDU"							:	[0x20,"ur",None],
		"UZBEK"							:	[0x43,"uz",None],
		"VIETNAMESE"					:	[0x2a,"vi",None]
	}
	
# Maps language name onto a default country code
LOCALE_MAP = \
	{
		"ENGLISH"						: "US",
		"AFRIKAANS"						: "ZA",
		"SPANISH"						: "ES",
		"GERMAN"							: "DE",
	}
	
# Wild card or <CLOSES_ALL> tag to the Closes clause indicating that an event 
#closes all other open events for the same entity
CLOSES_ALL_LEGACY = "*"
CLOSES_ALL = "<CLOSES_ALL>"

# The <CLOSES_ALL_NOTIFY> tag indicates that all events for the entity
# are closed by no notifications are generated
CLOSES_ALL_NO_NOTIFY = "<CLOSES_ALL_NO_NOTIFY>"
	
#------------------------------------------------------------------------

def ConstructListFromText(value):
	if value is None:
		return None

	list = string.split(value, ",")
	slist = []
	for item in list:
		slist.append(string.strip(item))
		
	return slist

#------------------------------------------------------------------------

# Ensures each entry in the list is capitalized per word
def Normalize(list):
	nlist = []
	for value in list:
		if value == string.upper(value) or value == string.lower(value):
			nlist.append(string.capitalize(value))
		else:
			nlist.append(value)
	return nlist

#------------------------------------------------------------------------

def PackageToDirName(package):
	return string.replace(package, ".", os.sep)

#------------------------------------------------------------------------

#===========================================================================
#
# This is the main class and is used to compile an event definition file.
# This will produce the following output:
#	1. A messages.mc file.
#	2. Support framework SQL installation and uninstallation scripts.
#	3. A set of Java classes, one for each defined event.
#	4. A user guide section.
# 	
#===========================================================================
class EventCompiler:

	COMPILER_VERSION = 1.0

	VALID_SECTIONS = \
		{
			"GLOBAL"			:	1,
			"EVENTS"			:	1
		}

	SECTION_KEYS = \
		{
			"GLOBAL"			:	\
				{
					"COMPILERVERSION"		:	1,
					"LANGUAGE"				:	1,
					"SUPPORTINTERFACES"	:	1
				},
			"EVENTS"			:	\
				{
					"EVENTID"				:	1,
					"EVENTNAME"				:	1,
					"CLOSES"					:	1,
					"STATUS"					:	1,
					"CATEGORIES"			:	1,
					"TITLE"					:	1,
					"MESSAGE"				:	1,
					"DESCRIPTION"			:	1,
					"ACTION"					:	1,
					"^Parameter\d+$"		:	1,
					"NOTIFYBYEMAIL"		:	1,			# Reqd for the support framework
					"NOTIFYBYPAGER"		:	1,			# Reqd for the support framework
					"SUPPORTCATEGORY"		:	1,			# Reqd for the support framework
					"SUPPORTEVENTID"		:	1,			# Reqd for the support framework
					"SUPPORTINTERFACES"	:	1			# Reqd for the support framework
				}
		}

	#------------------------------------------------------------------------

	def __init__(this, build_output_dir, events_config):
		this.build_output_dir = build_output_dir
		this.events_config = events_config
		this.events_package = this.events_config["EventsPackage"] + ".events"
		this.event_id_class = this.events_config["EventIdPackage"] + "." + this.events_config["EventIdClassName"]
		this.generate_java_classes = this.events_config["GenerateJavaClasses"]
		this.configuration = {}

		this.sh = Shell.Shell()

		this.java_dir = this.sh.joinPaths(this.build_output_dir, "java", PackageToDirName(this.events_package))
		this.sql_dir = this.sh.joinPaths(this.build_output_dir, "sql", "support_events")

		this.sh.makeAllDirs(this.java_dir)
		this.sh.makeAllDirs(this.sql_dir)
		
		this.line_number = 1
		this.events = {}
		this.num_deprecated = 0
		
		this.unmatched_closes = {}
		
		# list of events with >9 params
		this.warning_list = []
		
		this.writers = None
		
	#------------------------------------------------------------------------

	def PrintVersion(this):
		this.sh.log("EventCompiler v"+str(EventCompiler.COMPILER_VERSION))
		year = time.strftime ("%Y", time.localtime(time.time()))		
		this.sh.log("(c) Copyright ACI Worldwide, Inc. " + year + "")
		
	#------------------------------------------------------------------------
	
	def Compile(this, events_file_name):
		try:
			this.WrappedCompile(events_file_name)
			return 1
		except (RuntimeError, TypeError), detail:
			this.sh.logHeader("Exception in user code:")
			traceback.print_exc(file=sys.stdout)
			this.sh.log('-'*60)
			this.ParseError(detail)
			this.sh.log('='*60)
			return 0

	#------------------------------------------------------------------------
	
	def WrappedCompile(this, events_file_name):
		this.sh.log("Parsing event definitions ...")
		this.sh.log("  [" + events_file_name + "]")
		
		this.events_file = open(events_file_name,"r")
		current_section = None
		last_key_section = None
		global_config = {}
		current_event = None
		key = None
		value = ""
		while 1:
			line = this.NextLine()
			if line == "":
				break
				
			if this.IsLineComment(line) or this.IsEmptyLine(line):
				continue

			# Once we enter the Events section we stop checking for new
			# sections
			if current_section != "EVENTS":
				section = this.GetSectionName(line)
				if section is not None:
					if not EventCompiler.VALID_SECTIONS.has_key(section):
						this.ParseError("Unknown section name: '"+section+"'")
						return
				
					# New section, update our state and move on
					current_section = section
					continue

			# Oh but for Perl's chomp ... sigh
			if line[-1] == "\n":
				line = line[0:-1]

			#if string.find(line, "=") == -1:
			if re.compile("^\S+\s*=").search(line) is None:
				# If the line is not a key value pair we assume it is part of the
				# previous value. We reduce any leading whitespace to a single space.
				value = string.strip(value) + " " + string.lstrip(line)
			else:
				if last_key_section == "GLOBAL":
					global_config[key] = value
					if key == "COMPILERVERSION":
						reqd_ver = float(value)
						if reqd_ver > EventCompiler.COMPILER_VERSION:
							this.ParseError("This event definition requires a newer event compiler")
							return
					if key == "SUPPORTINTERFACES":
						global_config[key] = ConstructListFromText(value)
						for interface in global_config[key]:
							if len(interface) > 20:
								raise RuntimeError, "Support interface names may not be longer than 20 chars: '"+interface+"'"
								return
				elif last_key_section == "EVENTS":
					if key == "EVENTID":
						if current_event is not None:
							this.ProcessEvent(current_event)
						current_event = Event(this.events_package)
						current_event.SetDefaultSupportInterfaces(global_config["SUPPORTINTERFACES"])
						current_event.SetAdditionalJavaImports(this.GetAdditionalJavaImports())
						current_event.SetEventIdClass(this.event_id_class)

					# We've got the entire value for the previous key:value pair so
					# add it to the current event.
					if key is not None:
						current_event.SetValue(key, value)
			
				[key,value] = string.split(line, "=", 1)
				key = string.upper(string.strip(key))
				value = string.strip(value)
				last_key_section = current_section

				if not this.IsValidSectionKey(current_section, key):
					this.ParseError("Invalid key '"+key+"' for section '"+current_section+"'")
					return

				if((current_section == "EVENTS") and (this.writers is None)):
					if len(global_config) == 0:
						this.ParseError("No Global configuration found")
						return
					this.writers = this.GetWriters(global_config)
			
		current_event.SetValue(key, value)
		this.ProcessEvent(current_event)
		
		#
		# Check for unmatched "Closes" keys
		#
		if len(this.unmatched_closes) > 0:
			this.sh.log("")
			this.sh.log("  "+str(len(this.unmatched_closes))+" unmatched Closes key(s)")
			for key in this.unmatched_closes.keys():
				this.sh.log("  Unknown event '"+str(key)+"'")
			return
			
		#
		# Resolve the event names in each event's closes list into their
		# symbolic names
		#
		for event in this.events.values():
			event.ResolveClosesList(this.events)
		
		msg = "Found "+str(len(this.events)) + " event(s)"		
		if this.num_deprecated > 0:
			msg = msg + " ("+str(this.num_deprecated)+" deprecated)"
		this.sh.log(msg)
			
		#
		# Check for events with >9 params
		#
		for event in this.events.values():
			if len(event.GetParameterSources()) > 9:
				this.warning_list = this.warning_list + [event.GetEventName()+" ("+str(len(event.GetParameterSources()))+" parameters)"]
				
		if len(this.warning_list)>0:
			this.sh.log('WARNING: the following '+str( len(this.warning_list))+' events have more than 9 parameters.')
			this.sh.log('These events may not be displayed properly in the support framework.')
			for name in this.warning_list:
				this.sh.log(" - "+name)

		#
		# Generate all the Java classes
		#
		if this.generate_java_classes:
			this.sh.log("")
			this.sh.log("Generating Java classes")
			for event in this.events.values():
				event.GenerateJavaClass(this.sh, this.java_dir)

		#---------------------
		# do this if you want an events.txt file (like the other files aren't enough!)
		#for event in this.events.values():
		#	event.GenerateEventListEntry("events.txt")
		#---------------------
		
		#
		# Give the writers a chance to finish up.
		#
		for writer in this.writers.keys():
			this.writers[writer].FinalizeEvents()
		
		this.configuration = global_config

	#------------------------------------------------------------------------

	# Returns a map of [name, AbstractWriter] pairs. The keys are well-known
	# names (see the AbstractWriter class). This allows sub-classes to 
	# replace or remove specific writers easily. Sub-classes may introduce 
	# their own keys as the need arises.
	def GetWriters(this, global_config):
		writers = {}
		
		writers[AbstractWriter.WINDOWS_EVENT_LOG_WRITER] = MessagesMCWriter(this.sh, this.build_output_dir, this.events_config, global_config["LANGUAGE"])
		writers[AbstractWriter.SUPPORT_FRAMEWORK_WRITER] = SupportSQLWriter(this.sh, this.sql_dir, global_config["LANGUAGE"], global_config["SUPPORTINTERFACES"])
		writers[AbstractWriter.EVENT_ID_CLASS_WRITER] = EventIdWriter(this.sh, this.build_output_dir, this.events_config)
		
		# Default HTML Writer (used for documentation)
		writers[AbstractWriter.HTML_WRITER] = HTMLWriter(this.sh, this.build_output_dir)
		
		# Default ResourceBundle
		writers[AbstractWriter.RESOURCE_BUNDLE_DEFAULT_LOCALE_WRITER] = ResourceBundleWriter(this.java_dir, this.events_package)
		
		# Locale specific ResourceBundle
		writers[AbstractWriter.RESOURCE_BUNDLE_SPECIFIED_LOCALE_WRITER] = ResourceBundleWriter(this.java_dir, this.events_package, global_config["LANGUAGE"])
		
		return writers

	#------------------------------------------------------------------------

	# Returns a list of import statements that will be included in the
	# Event class import declarations.
	def GetAdditionalJavaImports(this):
		return None
		
	#------------------------------------------------------------------------

	def NextLine(this):
		line = this.events_file.readline()
		this.line_number = this.line_number + 1
		return line

	#------------------------------------------------------------------------

	def ParseError(this, msg):
		this.sh.log("Line "+str(this.line_number)+": "+str(msg))

	#------------------------------------------------------------------------
	
	def ProcessEvent(this, event):
		this.events[event.GetEventName()] = event
		
		closes = event.GetCloses()
		
		if closes is not None:
			for id in closes:
				if id <> CLOSES_ALL_LEGACY and id <> CLOSES_ALL and id <> CLOSES_ALL_NO_NOTIFY and not this.events.has_key(id):
					this.unmatched_closes[id] = event
			
		if this.unmatched_closes.has_key(event.GetEventName()):
			# Remove the unmatched entry
			del this.unmatched_closes[event.GetEventName()]
		
		for writer in this.writers.keys():
			this.writers[writer].AppendEvent(event)
		
		if event.IsDeprecated():
			this.num_deprecated = this.num_deprecated + 1

	#------------------------------------------------------------------------
	
	def IsLineComment(this, line):
		if re.compile("^\s*#").search(line) is not None:
			return 1
		return 0
	
	#------------------------------------------------------------------------
	
	def IsEmptyLine(this, line):
		s = string.strip(line)
		if s == "\n" or s == "":
			return 1
		return 0	

	#------------------------------------------------------------------------
	
	def GetSectionName(this, line):
		m = re.compile("^\s*\[(.*)\]").search(line) 
		if m is not None:
			return string.upper(string.strip(m.group(1)))
		return None
		
	#------------------------------------------------------------------------
	
	def GetGlobalConfiguration(this):
		return this.configuration	

	#------------------------------------------------------------------------
	
	def IsValidSectionKey(this, section, key):
		keys = EventCompiler.SECTION_KEYS[section]
		if keys.has_key(key):
			return 1
			
		# Otherwise iterate over the keys for the section and check
		# if any of them match as a regexp. This allows us to handle
		# things like Parameter<n>
		for test_key in EventCompiler.SECTION_KEYS[section].keys():
			if re.compile(test_key, re.IGNORECASE).search(key) is not None:
				return 1
				
		return 0

#===========================================================================
#
# This is the abstract base class for Writers used by the EventCompiler
# 	
#===========================================================================
class AbstractWriter:

	WINDOWS_EVENT_LOG_WRITER						= "WINDOWS_EVENT_LOG_WRITER"
	SUPPORT_FRAMEWORK_WRITER						= "SUPPORT_FRAMEWORK_WRITER"
	RESOURCE_BUNDLE_SPECIFIED_LOCALE_WRITER	= "RESOURCE_BUNDLE_SPECIFIED_LOCALE_WRITER"
	RESOURCE_BUNDLE_DEFAULT_LOCALE_WRITER		= "RESOURCE_BUNDLE_DEFAULT_LOCALE_WRITER"
	EVENT_ID_CLASS_WRITER							= "EVENT_ID_CLASS_WRITER"
	HTML_WRITER											= "HTML_WRITER"

	#---------------------------------------------------------------------------
	def __init__(this):
		pass
		
	#---------------------------------------------------------------------------
	def AppendEvent(this, event):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".AppendEvent()"
		
	#---------------------------------------------------------------------------
	# Subclasses can override this method if they want to do any final processing
	# once all events have been processed.
	def FinalizeEvents(this):
		pass

#===========================================================================
#
# This class is passed events as they are read by the event compiler and
# produces entries in a messages.mc file.
# 	
#===========================================================================
class MessagesMCWriter(AbstractWriter):

	#------------------------------------------------------------------------

	def __init__(this, sh, build_output_dir, events_config, language):
		AbstractWriter.__init__(this)
		this.sh = sh
		this.build_output_dir = build_output_dir
		this.events_config = events_config
		this.language = language
		try:
			this.lang_code = LANGUAGE_MAP[string.upper(language)][0]
		except KeyError:
			raise RuntimeError, "Unknown language: "+language

		this.eventlog_output_dir = this.sh.joinPaths(this.build_output_dir, "eventlog")
		this.sh.makeAllDirs(this.eventlog_output_dir)
		
		this.filename = this.sh.joinPaths(this.eventlog_output_dir, "messages.mc")
		this.file = FileWriter(this.filename)
		
		this.WriteHeader()

	#------------------------------------------------------------------------

	def WriteHeader(this):
		content = \
			[
			";/* LanguageNames=("+this.language+"="+str(this.lang_code)+":messages) */",
			""
			]
		
		this.file.WriteText(content)

	#------------------------------------------------------------------------

	def AppendEvent(this, event):
		
		scm = ScribeCategoryMap()
		scribes = scm.getScribes(event)
		
		content = \
			[
			";/**",
			";",
			";@description",
			";",
			"; "+event.GetDescription(),
			";",
			";@action",
			";",
			"; "+event.GetAction(),
			";",
			";@categories",
			"; "+string.join(event.GetCategories(),", "),
			";",
			";@scribes",
			"; "+scribes,
			";"
			]
		
		if event.IsDeprecated():
			content = content + \
			[
			";@status",
			"; <b>Deprecated</b>",
			";",
			]
		
		this.file.AppendText(content)
			
		content = \
			[
			";@parameters",
			";"
			]
		idx = 1
		for param in event.GetParameterDescriptions():
			if param is not None:
				content.append("; %"+str(idx)+": "+param)
				content.append(";")
			idx = idx+1
		this.file.AppendText(content)

		content = \
			[
			";*/",
			"",
			"MessageId="+str(event.GetEventId()),
			"Severity="+event.GetSeverity(),
			"Facility=Application",
			"SymbolicName="+event.GetSymbolicName(),
			"Language="+this.language,
			event.GetMessage(),
			".",
			"",
			";/*--------------------------------------------------------------------------*/",
			"",
			""
			]
		this.file.AppendText(content)

	#---------------------------------------------------------------------------#
	# Compiles the EventLog DLL and EventId.java class file.
	def FinalizeEvents(this):
		this.sh.logSubHeader("Windows Event Log DLL")
		
		this.sh.log("Compiling messages.mc ...")
		
		this.sh.pushDir(this.eventlog_output_dir)

		win_sdk_dir = os.getenv("WindowsSDKDir")
		if (win_sdk_dir is None or win_sdk_dir == ""):
			win_sdk_dir = this.sh.joinPaths("C:\Program Files","Microsoft SDKs", "Windows", "v7.1")
			
		#
		# Execute the mc.exe file to compile the messages.mc resource file. If the
		# UnicodeEvents key has been set in the "Events" configuration option,
		# then pass the "-u -U" parameter to the compiler to indicate the use
		# of a unicode enabled events file.
		#
		command = ""
		if (this.events_config["UnicodeEvents"]):
			command = '"' + win_sdk_dir + '\\Bin\\SetEnv.cmd" /x86 & mc -u -U messages.mc 2>&1'
		else:
			command = '"' + win_sdk_dir + '\\Bin\\SetEnv.cmd" /x86 & mc messages.mc 2>&1'
		
		stdout = this.sh.executeCommand(command, critical=True)
		lines = stdout.readlines()
		error_occurred = True
		for line in lines:
			this.sh.log(line)
			if ((line != "") and (line == "MC: Compiling messages.mc\n")):
				error_occurred = False
				
		if error_occurred:
			sys.exit(1)

		#
		# Execute rc.exe to build the binary resource file.
		#
		this.sh.log("Building message resource library ...")
		stdout = this.sh.executeCommand('"' + win_sdk_dir + '\\Bin\\SetEnv.cmd" /x86 & rc /fo messages.res messages.rc 2>&1', critical=True)
		lines = stdout.readlines()
		for line in lines:
			this.sh.log(line)
		
		this.sh.popDir()
		
		#
		# Link the resource binary so it can be loaded as a DLL.
		#
		this.sh.log("Linking message resource DLL ...")

		bin_dir = this.sh.joinPaths(this.build_output_dir, "bin")
		this.sh.makeAllDirs(bin_dir)

		stdout = this.sh.executeCommand(
			'"' + win_sdk_dir + '\\Bin\\SetEnv.cmd" /x86 & link ' + \
			"/NODEFAULTLIB /INCREMENTAL:NO /PDB:NONE /RELEASE /NOLOGO " + \
			"-entry:_DllMainCRTStartup@12 -dll " + this.eventlog_output_dir + \
			"\\messages.res  kernel32.lib advapi32.lib msvcrt.lib /MACHINE:x86 " + \
			"-out:" + bin_dir + "\\messages.dll", critical=True)
		lines = stdout.readlines()
		for line in lines:
			this.sh.log(line)
		
#===========================================================================
#
# This class is passed events as they are read by the event compiler and
# produces constant event ID entries in a Java class.
# 	
#===========================================================================
class EventIdWriter(AbstractWriter):

	#------------------------------------------------------------------------

	def __init__(this, sh, build_output_dir, events_config):
		AbstractWriter.__init__(this)
		this.sh = sh
		this.build_output_dir = build_output_dir
		this.events_config = events_config

		event_id_class_name = this.events_config["EventIdClassName"]
		event_id_package = this.events_config["EventIdPackage"]

		this.package_dir = this.sh.joinPaths(this.build_output_dir, "java", PackageToDirName(event_id_package))
		this.sh.makeAllDirs(this.package_dir)
		
		this.filename = this.sh.joinPaths(this.package_dir, event_id_class_name+".java")
		
		this.file = FileWriter(this.filename)
		
		this.WriteHeader()

	#------------------------------------------------------------------------

	def WriteHeader(this):
		header_file = open(this.events_config["EventIdHeaderFile"], "r")
		orig_content = header_file.readlines()
		header_file.close()
		
		year = time.strftime ("%Y", time.localtime(time.time()))
		content = []
		for line in orig_content:
			line = line.rstrip()
			line = string.replace(line, "__PACKAGE_NAME__", this.events_config["EventIdPackage"])
			line = string.replace(line, "__CLASS_NAME__", this.events_config["EventIdClassName"])
			line = string.replace(line, "__YEAR__", year)
			content.append(line)
		
		this.file.WriteText(content)

	#------------------------------------------------------------------------

	def AppendEvent(this, event):
		id = event.GetEventId()
		sev = event.GetSeverity()
		if (sev == "Error"):
			id = id | 0xC0000000L
		elif (sev == "Warning"):
			id = id | 0x80000000L;
		elif (sev == "Informational"):
			id = id | 0x40000000L;
		else:
			raise "Unknown severity : ["+str(sev)+"] for event "+str(id)
			
		hex_str = string.upper(hex(id))
		hex_str = "0x"+hex_str[2:]
		content = \
			[
			"	/** The numeric event ID for the "+event.GetEventName()+" event ("+str(event.GetEventId())+"). */",
			"	public static final int "+event.GetSymbolicName()+" = (int) "+hex_str+";"
			]
		
		this.file.AppendText(content)

	#---------------------------------------------------------------------------#
	# Compiles the EventLog DLL and EventId.java class file.
	def FinalizeEvents(this):
		header_file = open(this.events_config["EventIdFooterFile"], "r")
		orig_content = header_file.readlines()
		header_file.close()
		
		this.file.AppendText(orig_content)
		
#===========================================================================
#
# This class is passed events as they are read by the event compiler and
# produces entries in a properties file appropriate for use with Java's
# ResourceBundles.
# 	
#===========================================================================
class ResourceBundleWriter(AbstractWriter):

	BUNDLE_BASE_NAME = "EventDescriptions"

	#------------------------------------------------------------------------
	# package:			The package the generated properties should belong to.
	# language:			The language to generate a properties file for (None => default)
	def __init__(this, output_dir, package, language=None):
		AbstractWriter.__init__(this)
		
		this.package = package
		this.bundle = ResourceBundleWriter.BUNDLE_BASE_NAME

		this.language = language
		this.iso_language = None
		this.iso_country = None
		locale_str = ""
		if (language is not None):
			try:
				this.iso_language = LANGUAGE_MAP[string.upper(language)][1]
				this.iso_country = LANGUAGE_MAP[string.upper(language)][2]
				locale_str = "_" + this.iso_language
				if (this.iso_country is not None):
					locale_str = locale_str + "_" + this.iso_country
			except KeyError:
				raise RuntimeError, "Unknown language: "+language
		
		this.filename = os.path.join(output_dir, this.bundle + locale_str + ".properties")
		this.file = FileWriter(this.filename)
		this.WriteHeader()

	#------------------------------------------------------------------------

	def WriteHeader(this):
		content = \
			[
			"#",
			"# Language  ["+str(this.language)+"]",
			"# Locale    ["+str(this.iso_language)+"_"+str(this.iso_country)+"]",
			"#",
			""
			]
		
		this.file.WriteText(content)

	#------------------------------------------------------------------------

	def AppendEvent(this, event):
		scm = ScribeCategoryMap()
		scribes = scm.getScribes(event)
		
		content = \
			[
			"# "+event.GetEventName()
			]
		
		if (event.GetTitle() is not None):
			content.append(str(event.GetEventId())+".title="+event.GetTitle())
		
		content.append(str(event.GetEventId())+".message="+event.GetMessage())
		content.append("")
		
		this.file.AppendText(content)
		
#===========================================================================
#
# This class is passed events as they are read by the event compiler and
# produces the appropriate SQL install and uninstall scripts for the
# Support Framework
# 	
#===========================================================================
class SupportSQLWriter(AbstractWriter):


	INSTALL_SQL	= "support_events_data.sql"
	#INS_UPGRADE_SQL	= "support_events_ins_data_upgrade.sql"
	UPD_UPGRADE_SQL	= "support_events_upd_data_upgrade.sql"
	
	# opening/closing tags, defined here for consistency across the module
	RE_BEGIN_EVENT = re.compile(r"^---\{BEGIN EVENT:\s+NAME\((?P<NAME>\w+)\)\s+ID\((?P<ID>\d+)\)\}---$")
	RE_END_EVENT = re.compile(r"^---\{END EVENT:\s+ID\((?P<ID>\d+)\)\}---$")
	PRINTF_BEGIN_EVENT = "---{BEGIN EVENT: NAME(%(NAME)s) ID(%(ID)s)}---"
	PRINTF_END_EVENT = "---{END EVENT: ID(%(ID)s)}---"
	
	#------------------------------------------------------------------------

	def __init__(this, sh, output_dir, language, interfaces):
		AbstractWriter.__init__(this)
		this.sh = sh
		this.output_dir = output_dir
		this.language = language
		this.interfaces = interfaces
		
		# resolve the ISO language and country codes from the language
		
		this.iso_lang_code = LANGUAGE_MAP[string.upper(language)][1]
		this.iso_country_code = LOCALE_MAP[string.upper(language)]

		this.install_sql_name = this.sh.joinPaths(this.output_dir, SupportSQLWriter.INSTALL_SQL)		
		#this.ins_upgrade_sql_name = this.sh.joinPaths(this.output_dir, SupportSQLWriter.INS_UPGRADE_SQL)
		this.upd_upgrade_sql_name = this.sh.joinPaths(this.output_dir, SupportSQLWriter.UPD_UPGRADE_SQL)
		this.install_sql = FileWriter(this.install_sql_name)
		#this.ins_upgrade_sql = FileWriter(this.ins_upgrade_sql_name)
		this.upd_upgrade_sql = FileWriter(this.upd_upgrade_sql_name)

		this.WriteHeader(this.install_sql, "Install: Installs new support interface(s), events, and languages")		
		#this.WriteHeader(this.ins_upgrade_sql, "Upgrade: Installs new support interface(s), events, and languages")
		this.WriteHeader(this.upd_upgrade_sql, "Upgrade: Updates existing support interface(s), events, and languages")

		this.InstallInterfaces()
		
		this.InstallEvents()
				
	#------------------------------------------------------------------------

	def WriteHeader(this, sql_file, description):
		content = \
			[
			"--- ==============================================================",
			"--- Automatically generated Support Framework SQL script",
			"--- Purpose: "+description,
			"--- ==============================================================",
			""
			]
		
		sql_file.WriteText(content)

	#------------------------------------------------------------------------

	def InstallEvents(this):
		content = \
			[
			"",
			"----------------------------------------------------------------------",
			"--- Events",
			"----------------------------------------------------------------------",
			""
			]
		this.install_sql.AppendText(content)
		#this.ins_upgrade_sql.AppendText(content)
		this.upd_upgrade_sql.AppendText(content)

	#------------------------------------------------------------------------

	def InstallInterfaces(this):
		content = \
			[
			"----------------------------------------------------------------------",
			"--- Interfaces",
			"----------------------------------------------------------------------",
			""
			]

		this.install_sql.AppendText(content)			
		#this.ins_upgrade_sql.AppendText(content)
		this.upd_upgrade_sql.AppendText(content)
		
		for interface in this.interfaces:

			install_content	= \
				[
				"INSERT INTO support_event_interfaces (interface, retention_period) VALUES ('"+interface+"', 8)"
				]

			this.install_sql.AppendText(install_content)
			
			
			#
			# The section below is being commented out for the time being. We
			# currently do not support data uninstall via the database registry.
			# Hopefully, in the future we will.
			#
			
			#ins_upgrade_content = \
			#	[
			#	"--[BEGIN_UPGRADE_STEP]",
			#	"--[CONDITION NOT]",
			#	"	SELECT * FROM support_event_interfaces WHERE interface = '"+interface+"'",
			#	"--[INSTALL]",
			#	"	INSERT INTO support_event_interfaces (interface, retention_period) VALUES('"+interface+"', 8)",
			#	"--[UNINSTALL]",
			#	"	DELETE FROM support_event_interfaces WHERE interface = '"+interface+"'",
			#	"--[END_UPGRADE_STEP]",
			#	""
			#	]
				
			upd_upgrade_content = \
				[
				"--[BEGIN_UPGRADE_STEP]",
				"--[CONDITION NOT]",
				"	SELECT * FROM support_event_interfaces WHERE interface = '"+interface+"'",
				"--[INSTALL]",
				"	INSERT INTO support_event_interfaces (interface, retention_period) VALUES('"+interface+"', 8)",
				"--[END_UPGRADE_STEP]",
				""
				]	
			
			#this.ins_upgrade_sql.AppendText(ins_upgrade_content)
			this.upd_upgrade_sql.AppendText(upd_upgrade_content)
			
	#------------------------------------------------------------------------

	def AppendEvent(this, event):
		if event.ShouldNotifyByEmail():
			send_email = 1
		else:
			send_email = 0

		if event.ShouldNotifyByPager():
			send_pager = 1
		else:
			send_pager = 0
			
		final_interfaces = event.GetSupportInterfaces()
		if final_interfaces is None:
			final_interfaces = this.interfaces
			
		#
		# Generate installation sql code
		#
		event_parms = {
					"NAME"	: event.GetEventName(),
					"ID"	: event.GetSupportEventId(),
					}
		content = \
			[
			this.PRINTF_BEGIN_EVENT % event_parms,
			"---",
			"--- "+event.GetEventName()+" (Event "+str(event.GetSupportEventId())+")",
			"---"
			]
		this.install_sql.AppendText(content)
		#this.ins_upgrade_sql.AppendText(content)
		this.upd_upgrade_sql.AppendText(content)
		
		# Note: We don't update the severity, send_email or send_pager columns
		# for upgrades since these are modifiable by the user and we don't want to
		# annoy people by undoing all of their hard work during an upgrade.
		for interface in final_interfaces:

			content = \
				[
				"INSERT INTO "+
					"support_events(interface,event_id,severity,category,send_email,send_pager_email) "+
				"VALUES"+
					"("+
						"'"+interface+"',"+
						str(event.GetSupportEventId())+","+
						str(event.GetSupportSeverity())+","+
						str(event.GetSupportCategory())+","+
						str(send_email)+","+
						str(send_pager)+
					")",
				"",
				"INSERT INTO "+
					"support_event_descriptions(interface,event_id,iso_lang_code,iso_country_code,message) "+
				"VALUES"+
					"("+
						"'"+interface+"',"+
						str(event.GetSupportEventId())+","+
						"'"+this.iso_lang_code+"',"+
						"'"+this.iso_country_code+"',"+
						"'"+this.massageString(event.GetMessage())+"'"+
					")",
				this.PRINTF_END_EVENT % event_parms,
				"",
				]

			this.install_sql.AppendText(content)			
			
			#
			# The section below is being commented out for the time being. We
			# currently do not support data uninstall via the database registry.
			# Hopefully, in the future we will.
			#
			
			#content = \
			#	[
			#	
			#	#
			#	# Insert an event during a new install
			#	#
			#	
			#	"--[BEGIN_UPGRADE_STEP]",
			#	"--[CONDITION NOT]",
			#	"	SELECT * FROM support_events WHERE event_id = "+str(event.GetSupportEventId())+" AND interface='"+interface+"'",
			#	"--[INSTALL]",
			#	"	INSERT INTO "+
			#			"support_events(interface,event_id,severity,category,send_email,send_pager_email) "+
			#		"VALUES"+
			#			"("+
			#				"'"+interface+"',"+
			#				str(event.GetSupportEventId())+","+
			#				str(event.GetSupportSeverity())+","+
			#				str(event.GetSupportCategory())+","+
			#				str(send_email)+","+
			#				str(send_pager)+
			#			")",
			#	"--[UNINSTALL]",
			#	"	DELETE FROM support_events WHERE interface = '"+interface+"' AND event_id = "+str(event.GetSupportEventId()),
			#	"--[END_UPGRADE_STEP]",
			#	"",
			#	
			#	#
			#	# Install an event description during a new install
			#	#
			#	
			#	"--[BEGIN_UPGRADE_STEP]",
			#	"--[CONDITION NOT]",
			#	"	SELECT * FROM support_event_descriptions WHERE event_id = "+str(event.GetSupportEventId())+" AND interface='"+interface+"' AND iso_lang_code='"+this.iso_lang_code+"' AND iso_country_code='"+this.iso_country_code+"'",
			#	"--[INSTALL]",
			#	"	INSERT INTO "+
			#			"support_event_descriptions(interface,event_id,iso_lang_code,iso_country_code,message) "+
			#		"VALUES"+
			#			"("+
			#				"'"+interface+"',"+
			#				str(event.GetSupportEventId())+","+
			#				"'"+this.iso_lang_code+"',"+
			#				"'"+this.iso_country_code+"',"+
			#				"'"+this.massageString(event.GetMessage())+"'"+
			#			")",
			#	"--[UNINSTALL]",
			#	"	DELETE FROM support_event_descriptions WHERE event_id="+str(event.GetSupportEventId())+" AND interface='"+interface+"' AND iso_lang_code='"+this.iso_lang_code+"' AND iso_country_code='"+this.iso_country_code+"'",
			#	"--[END_UPGRADE_STEP]",
			#	""
			#	]
			#this.ins_upgrade_sql.AppendText(content)
			
			content = \
				[
				
				#
				# Existing events are not upgraded since all of their non-identifying attributes
				# are user configurable and we don't want to undo user changes.
				#
				
				#
				# Make sure any new events are inserted on an upgrade.
				#
				
				"--[BEGIN_UPGRADE_STEP]",
				"--[CONDITION NOT]",
				"	SELECT * FROM support_events WHERE event_id = "+str(event.GetSupportEventId())+" AND interface='"+interface+"'",
				"--[INSTALL]",
				"	INSERT INTO "+
						"support_events(interface,event_id,severity,category,send_email,send_pager_email) "+
					"VALUES"+
						"("+
							"'"+interface+"',"+
							str(event.GetSupportEventId())+","+
							str(event.GetSupportSeverity())+","+
							str(event.GetSupportCategory())+","+
							str(send_email)+","+
							str(send_pager)+
						")",
				"--[END_UPGRADE_STEP]",
				"",
				
				#
				# Install an event description during an upgrade
				#
				
				"--[BEGIN_UPGRADE_STEP]",
				"--[CONDITION NOT]",
				"	SELECT * FROM support_event_descriptions WHERE event_id = "+str(event.GetSupportEventId())+" AND interface='"+interface+"' AND iso_lang_code='"+this.iso_lang_code+"' AND iso_country_code='"+this.iso_country_code+"'",
				"--[INSTALL]",
				"	INSERT INTO "+
						"support_event_descriptions(interface,event_id,iso_lang_code,iso_country_code,message) "+
					"VALUES"+
						"("+
							"'"+interface+"',"+
							str(event.GetSupportEventId())+","+
							"'"+this.iso_lang_code+"',"+
							"'"+this.iso_country_code+"',"+
							"'"+this.massageString(event.GetMessage())+"'"+
						")",
				"--[END_UPGRADE_STEP]",
				"",
			
				#
				# Update an event description during an upgrade.
				#
				
				"--[BEGIN_UPGRADE_STEP]",
				"--[CONDITION]",
				"	SELECT e.*, d.message, d.iso_lang_code, d.iso_country_code FROM support_events AS e INNER JOIN support_event_descriptions AS d ON e.event_id = d.event_id AND e.interface = d.interface",
				"	WHERE e.event_id = "+str(event.GetSupportEventId())+" AND e.interface='"+interface+"'", 
				"	AND d.message<>'"+this.massageString(event.GetMessage())+"' AND d.iso_lang_code='"+this.iso_lang_code+"' AND d.iso_country_code='"+this.iso_country_code+"'",
				"--[DUPLICATE support_event_descriptions AS ${rollback.object.group.realtime}_sfevtdc]",
				"	INSERT INTO ${rollback.object.group.realtime}_sfevtdc SELECT * FROM support_event_descriptions WHERE "+
						"event_id = "+str(event.GetSupportEventId())+" AND "+
						"interface = '"+interface+"' AND "+
						"iso_lang_code = '"+this.iso_lang_code+"' AND",
						"iso_country_code = '"+this.iso_country_code+"'",
				"--[INSTALL]",
				"	UPDATE "+
						"support_event_descriptions "+
					"SET "+
						"message = '"+this.massageString(event.GetMessage())+"' "+
					"WHERE "+
						"event_id = "+str(event.GetSupportEventId())+" AND "+
						"interface = '"+interface+"' AND "+
						"iso_lang_code = '"+this.iso_lang_code+"' AND",
						"iso_country_code = '"+this.iso_country_code+"'",
				"--[ROLLBACK]",
				"	UPDATE ",
				"		support_event_descriptions ",
				"	SET ",
				"		message = (SELECT message FROM ${rollback.object.group.realtime}_sfevtdc WHERE "+
							"event_id = "+str(event.GetSupportEventId())+" AND "+
							"interface = '"+interface+"' AND "+
							"iso_lang_code = '"+this.iso_lang_code+"' AND",
							"iso_country_code = '"+this.iso_country_code+"')",
				"	WHERE "+
						"event_id = "+str(event.GetSupportEventId())+" AND "+
						"interface = '"+interface+"' AND "+
						"iso_lang_code = '"+this.iso_lang_code+"' AND",
						"iso_country_code = '"+this.iso_country_code+"'",
				"--[END_UPGRADE_STEP]",
				this.PRINTF_END_EVENT % event_parms,
				""
				]
			
			this.upd_upgrade_sql.AppendText(content)
			
	#------------------------------------------------------------------------
	
	def massageString(this,s):
		
		# replace quotes where necessary
		s = this.escapeSQLString(s)
		
		# replace %10 up to %40 parameters with '[unknown]'
		# any events out there with more than 40 parameters?
		for i in range(10,41):
			param = '%'+str(i)
			s = string.replace(s, param, "[unknown]")
			
		return s
		
	#------------------------------------------------------------------------
	
	def escapeSQLString(this, s):
		return string.replace(s, "'", "''")
		
#===========================================================================
#
# This class is able to split the SQL files written by SupportSQLWriter
# instances into sections belonging to the events they were generated for.
# 	
#===========================================================================
class SupportSQLExtractor(object):
	def __init__(this, filename):
		
		this.events_id = {}
		this.events_name = {}
		
		# read file contents, split into lines and then parse the lines to
		# split the SQL by event name/id
		# note: no exception handling is done on the file operations, since
		# this object can do nothing useful if anything fails at this point
		file = open(filename, "r")
		lines = file.readlines()
		file.close()
		this.parseContents(lines)
		
	def parseContents(this, lines):
		current_id = None
		current_name = None
		current_sql = []
		
		for line in lines:
			if current_id is None:
				# look for an event begin tag
				match = SupportSQLWriter.RE_BEGIN_EVENT.match(line)
				
				if match:
					# found new event begin tag, start accumulating SQL
					current_id = int(match.group("ID"))
					current_name = match.group("NAME")
					
					this.events_id[current_id] = current_sql
					this.events_name[current_name] = current_sql
			else:
				# already inside event SQL, look for end tag
				match = SupportSQLWriter.RE_END_EVENT.match(line)
				
				if match:
					# found end tag, clear state to look for the next event
					if int(match.group("ID")) != current_id:
						raise Exception("Found unexpected closing tag for "
									"event %s, was expecting %s (%i)"\
									% (match.group("ID"), current_name, current_id))
						
					current_id = None
					current_name = None
					current_sql = []
				else:
					# still inside event SQL, add it to the current event
					current_sql.append(line)
					
		if current_id is not None:
			raise Exception("No closing tag found for %s (event %i)" % (current_name, current_id))
			
	def getSqlForEventId(this, id):
		return this.events_id.get(int(id), None)
	
	def getSqlForEventName(this, name):
		return this.events_name.get(name, None)
	
#===========================================================================
#
# This class is passed events as they are read by the event compiler and
# produces the appropriate HTML to be used to display the events in the
# user guides.
# 	
#===========================================================================
class HTMLWriter(AbstractWriter):

	#---------------------------------------------------------------------------
	def __init__(this, sh, output_dir):
		AbstractWriter.__init__(this)
		this.sh = sh
		
		this.filename = this.sh.joinPaths(output_dir, "eventlog", "eventlog.htm")
		this.file = FileWriter(this.filename)
		
		content = \
			[
				"<html>",
				"<head>",
				"<title>Events</title>",
				'<LINK REL="StyleSheet" HREF="MosaicHelp.css"></HEAD>',
				"</head>",
				"<body>",
				"<h1>Events</h1>",
				"<p>",
				"The events that this application or one of its components can log ",
				"to the Windows Event Log, Tracing or the Support ",
				"Framework are described in this section.",
				"</p>"
			]
			
		this.file.WriteText(content)
		
	#---------------------------------------------------------------------------
	def AppendEvent(this, event):
		content = \
			[
				"<h2>Event %s</h2>" % (event.GetEventId()),
				"<table cellpadding=\"2\" cellspacing=\"2\" border=\"0\">",
				"<tr>",
				"<td width=\"130\" valign=\"TOP\" colspan=\"2\"><p><b>Severity:</b></p></td>",
				"<td><p>%s</p></td>" % (event.GetSeverity()),
				"</tr>",
				"<tr>",
				"<td width=\"130\" valign=\"TOP\" colspan=\"2\"><p><b>Symbolic Name:</b></td>",
				"<td><p>%s</p></td>" % (event.GetSymbolicName()),
				"</tr>",
				"<tr>",
				"<td width=\"130\" valign=\"TOP\" colspan=\"2\"><p><b>Categories:</b></td>",
				"<td><p>%s</p></td>" % (string.join(event.GetCategories(),', ')),
				"</tr>",
				"<tr>",
				"<td width=\"130\" valign=\"TOP\" colspan=\"2\"><p><b>Scribes:</b></td>",
				"<td><p>%s</p></td>" % (ScribeCategoryMap().getScribes(event)),
				"</tr>",
			]
			
		if event.IsDeprecated():
			content += \
			[
				"<tr>",
				"<td width=\"130\" valign=\"TOP\" colspan=\"2\"><p><b>Status:</b></td>",
				"<td><p><b>Deprecated</b></p></td>",
				"</tr>",
			]

		content += \
		[
			"<tr>",
			"<td width=\"130\" valign=\"TOP\" colspan=\"2\"><p><b>Message:</b></p></td>",
			"</tr>",
			"<tr>",
			"<td width=\"20\" valign=\"TOP\">&nbsp;</td>",
			"<td width=\"100\" valign=\"TOP\"><p><b>Text:</b></p></td>",
			"<td><p><em>%s</em></p></td>" % (this.replaceHTMLSpecialChars(event.GetMessage())),
			"</tr>"
		]
			
		index = 1
		for parameter_description in event.GetParameterDescriptions():
			if parameter_description <> None:
				content += \
					[
						"<tr>",	
						"<td width=\"20\" valign=\"TOP\">&nbsp;</td>",
						"<td width=\"110\" valign=\"TOP\"><p><b>Parameter %" + str(index) + ":</b></p></td>",
						"<td><p>%s</p></td>" % (parameter_description),
						"</tr>"
					]
			index += 1
				
				
		content += \
			[
				"<tr>",
				"<td width=\"130\" valign=\"TOP\" colspan=\"2\"><p><b>Description:</b></p></td>",
				"<td><p>%s</p></td>" % (event.GetDescription()),
				"</tr>",
				"<tr>",
				"<td width=\"130\" valign=\"TOP\" colspan=\"2\"><p><b>Action:</b></p></td>",
				"<td><p>%s</p></td>" % (event.GetAction()),
				"</tr>",
				"</table>"
			]
		
		this.file.AppendText(content)
		
	#---------------------------------------------------------------------------
	def FinalizeEvents(this):
		content = \
			[
				"</body>",
				"</html>"
			]
		
		this.file.AppendText(content)
		
	#---------------------------------------------------------------------------
	def replaceHTMLSpecialChars(this, text):
		if (text is not None):
			text = text.replace("&", "&amp;")
			text = text.replace("<", "&lt;")
			text = text.replace(">", "&gt;")
			text = text.replace("%n", "<br>")
		return text

#===========================================================================
#
# This class encapsulates an event as parsed from the event definition
# file
#
#===========================================================================
class Event:

	EVENT_ID = 0

	#------------------------------------------------------------------------

	def __init__(this, events_package):
		this.event_id = None
		this.support_event_id = None
		this.event_name = None
		this.closes = None
		this.closes_support_ids = None
		this.categories = []
		this.title = None
		this.message = None
		this.description = None
		this.action = None
		this.parameter_descs = []
		this.parameter_sources = []
		this.support_interfaces = None
		this.default_support_interfaces = None
		this.deprecated = 0
		this.event_id_class = None
		this.package = events_package
		this.additional_java_imports = None
		
		this.symbolic_name = None
		
	#------------------------------------------------------------------------

	def GetNextEventID(this, value):
		if value[0] == "+":
			Event.EVENT_ID = Event.EVENT_ID + int(value[1:])
		else:
			Event.EVENT_ID = int(value)
		return Event.EVENT_ID

	#------------------------------------------------------------------------

	def SetValue(this, key, value):
		if key == "EVENTID":
			this.event_id = this.GetNextEventID(value)
			if this.support_event_id is None:
				this.support_event_id = this.event_id                     
		elif key == "EVENTNAME":
			this.event_name = value
			this.event_name = string.upper(this.event_name[0]) + this.event_name[1:]
		elif key == "STATUS":
			if string.lower(value) == "deprecated":
				this.deprecated = 1
		elif key == "CATEGORIES":
			this.categories = Normalize(ConstructListFromText(value))
			this.GetSeverity()
		elif key == "CLOSES":
			this.closes = ConstructListFromText(value)
		elif key == "TITLE":
			this.title = value
		elif key == "MESSAGE":
			this.message = value
		elif key == "DESCRIPTION":
			this.description = value
		elif key == "ACTION":
			this.action = value
		elif key[0:9] == "PARAMETER":
			param_num = int(key[9:])
			[param_source, param_value] = this.ParseParameter(value)
			
			if string.find(param_value, "%i") != -1:
				raise RuntimeError, "Parameter "+str(param_num)+" uses '%i'. Replace with ApplicationContext"
			if string.find(param_value, "%e") != -1:
				raise RuntimeError, "Parameter "+str(param_num)+" uses '%e'. Replace with InterchangeContext or TerminalContext"

			this.SetAtWithGrow(this.parameter_descs, param_num-1, param_value)
			this.SetAtWithGrow(this.parameter_sources, param_num-1, param_source)
		elif key == "SUPPORTEVENTID":
			this.support_event_id = value
		elif key == "NOTIFYBYEMAIL":
			value = string.lower(value)
			if value == "true":
				this.notify_by_email = 1
			elif value == "false":
				this.notify_by_email = 0
			else:
				raise RuntimeError, "Illegal value for NotifyByEmail key: expected true or false"
		elif key == "NOTIFYBYPAGER":
			value = string.lower(value)
			if value == "true":
				this.notify_by_pager = 1
			elif value == "false":
				this.notify_by_pager = 0
			else:
				raise RuntimeError, "Illegal value for NotifyByPager key: expected true or false"
		elif key == "SUPPORTINTERFACES":
			this.support_interfaces = ConstructListFromText(value)
			for interface in this.support_interfaces:
				matched = 0
				for chk in this.default_support_interfaces:
					if string.lower(interface) == string.lower(chk):
						matched = 1
				if matched == 0:
					raise RuntimeError, "Unknown support interface: "+interface
		else:
			raise RuntimeError, "Unknown key in Event.SetValue(): '"+key+"'"

	#------------------------------------------------------------------------

	def SetAtWithGrow(this, array, index, item):
		while len(array) < index+1:
			array.append(None)
		array[index] = item
		
	#------------------------------------------------------------------------

	def GetSymbolicName(this):
		if this.symbolic_name is not None:
			return this.symbolic_name
			
		this.symbolic_name = ""
		
		for ch in this.event_name:
			if ch in string.uppercase:
				this.symbolic_name = this.symbolic_name + "_"
			this.symbolic_name = this.symbolic_name + ch
		
		# Throw away the leading '_' and capitalize the whole string
		this.symbolic_name = string.upper(this.symbolic_name[1:])
		this.symbolic_name = string.replace(this.symbolic_name,' ','_')
		
		return this.symbolic_name
		
	#------------------------------------------------------------------------
	
	def ParseParameter(this, value):
		try:
			[source, text] = string.split(value, ":", 1)
		except:
			raise RuntimeError, "Parameter source not specified"
		source = string.strip(source)
		text = string.strip(text)
		
		m = re.compile("^Detail\[(\d+)\]$").search(source)
		if m is not None:
			source = int(m.group(1))
		else:
			# Sanity check they haven't got a Detail[n] wrong
			if string.find(source, "[") != -1:
				raise RuntimeError, "Invalid parameter source: '"+source+"'"
		
		return [source, text]
		
	#------------------------------------------------------------------------

	def SetDefaultSupportInterfaces(this, list):
		this.default_support_interfaces = list

	#------------------------------------------------------------------------

	def SetEventIdClass(this, event_id_class):
		this.event_id_class = event_id_class

	#------------------------------------------------------------------------

	def SetAdditionalJavaImports(this, additional_java_imports):
		this.additional_java_imports = additional_java_imports
	
	#------------------------------------------------------------------------

	def GetEventId(this):
		return this.event_id
		
	#------------------------------------------------------------------------

	def ResolveClosesList(this, events_by_name):
		if this.closes is not None:
			new_closes = []
			this.closes_support_ids = []
			for name in this.closes:
				if name == CLOSES_ALL_LEGACY or name == CLOSES_ALL or name == CLOSES_ALL_NO_NOTIFY:
					new_closes.append(name)
					this.closes_support_ids.append(name)
				else:
					new_closes.append(events_by_name[name].GetSymbolicName())
					this.closes_support_ids.append(name)
			this.closes = new_closes
	
	#------------------------------------------------------------------------

	def GetCloses(this):
		return this.closes
	
	#------------------------------------------------------------------------

	def GetClosesSupportIds(this):	
		return this.closes_support_ids

	#------------------------------------------------------------------------

	def GetSupportEventId(this):
		return this.support_event_id
		
	#------------------------------------------------------------------------

	def IsDeprecated(this):
		return this.deprecated

	#------------------------------------------------------------------------

	def ShouldNotifyByEmail(this):
		return this.notify_by_email

	#------------------------------------------------------------------------

	def ShouldNotifyByPager(this):
		return this.notify_by_pager

	#------------------------------------------------------------------------

	def GetEventName(this):
		return this.event_name

	#------------------------------------------------------------------------

	def GetSeverity(this):
		if "Error" in this.categories:
			this.notify_by_email = 1
			this.notify_by_pager = 1
			return "Error"
		if "Warning" in this.categories:
			this.notify_by_email = 1
			this.notify_by_pager = 1
			return "Warning"
		if "Informational" in this.categories:
			this.notify_by_email = 0
			this.notify_by_pager = 0
			return "Informational"
			
		raise RuntimeError, "Unable to determine severity for event "+this.GetEventName()+": "+str(this.categories)

	#------------------------------------------------------------------------

	def GetDescription(this):
		return this.description

	#------------------------------------------------------------------------

	def GetAction(this):
		return this.action

	#------------------------------------------------------------------------

	def GetTitle(this):
		return this.title

	#------------------------------------------------------------------------

	def GetMessage(this):
		return this.message

	#------------------------------------------------------------------------

	def GetSupportSeverity(this):
		# 0: Informational 	---> Info
		# 1: Error				---> Critical
		# 2: Warning			---> Suspect
		severity_map = {"Informational":0,"Error":1,"Warning":2}
		return severity_map[this.GetSeverity()]

	#------------------------------------------------------------------------

	def GetSupportCategory(this):
		# See postilion.realtime.sdk.support.Support.EventCategory:
		#	GENERAL						= 0
		#	SECURITY						= 1
		#	MEDIA_REPLENISHMENT		= 2
		#	SUPPLIES_REPLENISHMENT	= 3
		if "GeneralSupportTeam" in this.categories:
			return 0
		if "SecuritySupportTeam" in this.categories:
			return 1
		if "MediaReplenishmentSupportTeam" in this.categories:
			return 2
		if "SuppliesReplenishmentSupportTeam" in this.categories:
			return 3

		# Default to general
		return 0

	#------------------------------------------------------------------------

	def GetCategories(this):
		return this.categories

	#------------------------------------------------------------------------

	def GetParameterDescriptions(this):
		return this.parameter_descs
		
	#------------------------------------------------------------------------

	def GetParameterSources(this):
		return this.parameter_sources

	#------------------------------------------------------------------------

	def GetSupportInterfaces(this):
		if this.support_interfaces is not None:
			return this.support_interfaces
		return this.default_support_interfaces
		
	#------------------------------------------------------------------------
	
	def GenerateEventListEntry(this, file_name):
		file = FileWriter(file_name)
		content = [this.GetEventName()+"	"+str(this.GetEventId())+"	"+str(this.GetSupportEventId())+"	"+string.join(this.GetCategories(),"	")]
		file.AppendText(content)

	#------------------------------------------------------------------------

	def GenerateJavaClass(this, sh, java_dir):
		class_name = this.GetEventName()
		event_class = FileWriter(sh.joinPaths(java_dir, class_name+".java"))
		
		categories = this.GetCategories()
		java_categories = "new ACategory[]{"+string.join(categories,".getInstance(), ")+".getInstance()}"
		
		java_imports = \
			[
		 		"import postilion.realtime.sdk.eventrecorder.categories.*;",
		 		"import postilion.realtime.sdk.eventrecorder.contexts.*;",
		 	]

		#This is necessary because of the naming conflict with java.lang.Error
		if "Error" in categories:
		 		java_imports.append("import postilion.realtime.sdk.eventrecorder.categories.Error;")
		
		if this.additional_java_imports is not None:
			java_imports = java_imports + this.additional_java_imports
		
		closes = this.GetCloses()
		if closes is None:
			java_closes = "null"
		elif CLOSES_ALL_LEGACY in closes:
			java_closes = "AEventRecord.CLOSES_ALL"
		elif CLOSES_ALL in closes:
			java_closes = "AEventRecord.CLOSES_ALL"
		elif CLOSES_ALL_NO_NOTIFY in closes:
			java_closes = "AEventRecord.CLOSES_ALL_NO_NOTIFY"
		else:
			java_closes = "new int[]{"+this.event_id_class+"."+string.join(closes, ", "+this.event_id_class+".")+"}";
			
		closes_support_ids = this.GetClosesSupportIds()
		if closes_support_ids is None:
			java_closes_support_ids = "null"
		elif CLOSES_ALL_LEGACY in closes_support_ids:
			java_closes_support_ids = "AEventRecord.CLOSES_ALL"
		elif CLOSES_ALL in closes_support_ids:
			java_closes_support_ids = "AEventRecord.CLOSES_ALL"
		elif CLOSES_ALL_NO_NOTIFY in closes_support_ids:
			java_closes_support_ids = "AEventRecord.CLOSES_ALL_NO_NOTIFY"
		else:
			java_closes_support_ids = "new int[]{"+string.join(closes_support_ids, ".SUPPORT_ID, ")+".SUPPORT_ID}";
			
		if len(this.GetParameterSources()) == 0:
			java_param_sources = "null"
		else:
			java_param_sources = []
			for source in this.GetParameterSources():
				if source is None:
					java_param_sources.append("null")
				elif type(source) is types.IntType:
					java_param_sources.append("Integer.valueOf("+str(source)+")")
				else:
					java_param_sources.append(source+".class")
			java_param_sources = string.join(java_param_sources, ", ")
			java_param_sources = "new Object[]{"+java_param_sources+"}"

		event_id = this.event_id_class+"."+this.GetSymbolicName()
		support_id = this.GetSupportEventId()
		if support_id == this.GetEventId():
			support_id = "AEventRecord.getLowWord("+event_id+")"
		else:
			support_id = str(this.GetSupportEventId())
			
		if len(this.GetSupportInterfaces()) == 1:
			support_interface = this.GetSupportInterfaces()[0]
		else:
			support_interface = None
			
		status_str = ""
		if this.IsDeprecated():
			status_str = "@deprecated"

		year = time.strftime ("%Y", time.localtime(time.time()))		
		content = \
			[
			"/*",
			" * Copyright (c) "+year+" by ACI Worldwide, Inc.",
			" * All rights reserved.",
			" *",
			" * This software is the confidential and proprietary information",
			" * of ACI Worldwide Inc (\"Confidential Information\"). You shall",
			" * not disclose such Confidential Information and shall use it",
			" * only in accordance with the terms of the license agreement",
			" * you entered with ACI Worldwide Inc.",
			" */",
			"",
			"package "+str(this.package)+";",
			"",
			"import postilion.realtime.sdk.eventrecorder.*;"
			] + java_imports + \
			[
			"",
			"//====================================================================",
			"//  This class was automatically generated by EventRecorderTools.py",
			"//====================================================================",
			"",
			"/**",
			" * " + this.GetDescription()+".",
			" * <p>",
			" * Event ID: " +str(this.GetEventId()),
			" * " + status_str,
			" */",
			"",
			"public class "+class_name,
			"	extends AEventRecord",
			"{",
			"	private static final Object[] PARAM_SOURCES 		= "+java_param_sources+";",
			"	private static final int[] CLOSES 					= "+java_closes+";",
			"	private static final int[] CLOSES_SUPPORT_IDS	= "+java_closes_support_ids+";",
			]
		event_class.WriteText(content)

		if support_interface is not None:
			content = \
				[
				"	private static final String SUPPORT_INTERFACE 	= \""+support_interface+"\";",
				]
			event_class.AppendText(content)
			
		content = \
			[
			"",
			"	/** The numeric event ID for this event. */",
			"	public static final int EVENT_ID 					= "+event_id+";",
			"",
			"	/** The numeric support event ID for this event. */",
			"	public static final int SUPPORT_ID 					= "+support_id+";",
			""
			]
		event_class.AppendText(content)

		if support_interface is not None:
			#
			# Single support interface specified, so we can force it in our
			# generated constructor(s)
			#
			content = \
				[
				"	",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 */",
				"	public "+class_name+"()",
				"	{",
				"		this((AContext[])null, (Object[])null, (byte[])null);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param context",
				"	 *		contextual information for this event",
				"	 * @param detail",
				"	 * 	parameter values for this event",
				"	 * @param data",
				"	 *		The optional binary data associated with this event.  Could be in the",
				"	 *		clear or desensitized.  May be <code>null</code>.  Also see methods",
				"	 * 	<code>{@link AEventRecord#setData(byte[])}</code>, ",
				"	 * 	<code>{@link AEventRecord#setData(byte[], byte[])}</code>,",
				"	 * 	<code>{@link AEventRecord#setData(BinaryEventData)}</code>, and",
				"	 * 	<code>{@link AEventRecord#getData()}</code>.",
				"	 */",
				"	public "+class_name+"(AContext[] context, Object[] detail, byte[] data)",
				"	{",
				"		super(",
				"			EVENT_ID,",
				"			SUPPORT_INTERFACE,",
				"			SUPPORT_ID,",
				"			"+java_categories+",",
				"			context,",
				"			detail,",
				"			PARAM_SOURCES,",
				"			CLOSES,",
				"			CLOSES_SUPPORT_IDS,",
				"			data);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param context",
				"	 *		contextual information for this event",
				"	 * @param detail",
				"	 * 	parameter values for this event",
				"	 */",
				"	public "+class_name+"(AContext[] context, Object[] detail)",
				"	{",
				"		this(context, detail, (byte[])null);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param detail",
				"	 * 	parameter values for this event",
				"	 */",
				"	public "+class_name+"(Object[] detail)",
				"	{",
				"		this((AContext[])null, detail, (byte[])null);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param detail",
				"	 * 	parameter values for this event",
				"	 * @param data",
				"	 *		The optional binary data associated with this event.  Could be in the",
				"	 *		clear or desensitized.  May be <code>null</code>.  Also see methods",
				"	 * 	<code>{@link AEventRecord#setData(byte[])}</code>, ",
				"	 * 	<code>{@link AEventRecord#setData(byte[], byte[])}</code>,",
				"	 * 	<code>{@link AEventRecord#setData(BinaryEventData)}</code>, and",
				"	 * 	<code>{@link AEventRecord#getData()}</code>.",
				"	 */",
				"	public "+class_name+"(Object[] detail, byte[] data)",
				"	{",
				"		this((AContext[])null, detail, data);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param context",
				"	 *		contextual information for this event",
				"	 */",
				"	public "+class_name+"(AContext[] context)",
				"	{",
				"		this(context, (Object[])null, (byte[])null);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param context",
				"	 *		contextual information for this event",
				"	 * @param data",
				"	 *		The optional binary data associated with this event.  Could be in the",
				"	 *		clear or desensitized.  May be <code>null</code>.  Also see methods",
				"	 * 	<code>{@link AEventRecord#setData(byte[])}</code>, ",
				"	 * 	<code>{@link AEventRecord#setData(byte[], byte[])}</code>,",
				"	 * 	<code>{@link AEventRecord#setData(BinaryEventData)}</code>, and",
				"	 * 	<code>{@link AEventRecord#getData()}</code>.",
				"	 */",
				"	public "+class_name+"(AContext[] context, byte[] data)",
				"	{",
				"		this(context, (Object[])null, data);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param data",
				"	 *		The optional binary data associated with this event.  Could be in the",
				"	 *		clear or desensitized.  May be <code>null</code>.  Also see methods",
				"	 * 	<code>{@link AEventRecord#setData(byte[])}</code>, ",
				"	 * 	<code>{@link AEventRecord#setData(byte[], byte[])}</code>,",
				"	 * 	<code>{@link AEventRecord#setData(BinaryEventData)}</code>, and",
				"	 * 	<code>{@link AEventRecord#getData()}</code>.",
				"	 */",
				"	public "+class_name+"(byte[] data)",
				"	{",
				"		this((AContext[])null, (Object[])null, data);",
				"	}"
				]
		else:
			#
			# Multiple support interfaces specified, so we add generate
			# constructors that take the support interface as a parameter
			#
			content = \
				[
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param support_interface",
				"	 *		the support interface this event should be reported against",
				"	 * @param context",
				"	 *		contextual information for this event",
				"	 * @param detail",
				"	 * 	parameter values for this event",
				"	 * @param data",
				"	 *		The optional binary data associated with this event.  Could be in the",
				"	 *		clear or desensitized.  May be <code>null</code>.  Also see methods",
				"	 * 	<code>{@link AEventRecord#setData(byte[])}</code>, ",
				"	 * 	<code>{@link AEventRecord#setData(byte[], byte[])}</code>,",
				"	 * 	<code>{@link AEventRecord#setData(BinaryEventData)}</code>, and",
				"	 * 	<code>{@link AEventRecord#getData()}</code>.",
				"	 */",
				"	public "+class_name+"(String support_interface, AContext[] context, Object[] detail, byte[] data)",
				"	{",
				"		super(",
				"			EVENT_ID,",
				"			support_interface,",
				"			SUPPORT_ID,",
				"			"+java_categories+",",
				"			context,",
				"			detail,",
				"			PARAM_SOURCES,",
				"			CLOSES,",
				"			CLOSES_SUPPORT_IDS,",
				"			data);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param support_interface",
				"	 *		the support interface this event should be reported against",
				"	 * @param context",
				"	 *		contextual information for this event",
				"	 * @param detail",
				"	 * 	parameter values for this event",
				"	 */",
				"	public "+class_name+"(String support_interface, AContext[] context, Object[] detail)",
				"	{",
				"		this(support_interface, context, detail, (byte[])null);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param support_interface",
				"	 *		the support interface this event should be reported against",
				"	 * @param detail",
				"	 * 	parameter values for this event",
				"	 */",
				"	public "+class_name+"(String support_interface, Object[] detail)",
				"	{",
				"		this(support_interface, (AContext[])null, detail, (byte[])null);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param support_interface",
				"	 *		the support interface this event should be reported against",
				"	 * @param detail",
				"	 * 	parameter values for this event",
				"	 * @param data",
				"	 *		The optional binary data associated with this event.  Could be in the",
				"	 *		clear or desensitized.  May be <code>null</code>.  Also see methods",
				"	 * 	<code>{@link AEventRecord#setData(byte[])}</code>, ",
				"	 * 	<code>{@link AEventRecord#setData(byte[], byte[])}</code>,",
				"	 * 	<code>{@link AEventRecord#setData(BinaryEventData)}</code>, and",
				"	 * 	<code>{@link AEventRecord#getData()}</code>.",
				"	 */",
				"	public "+class_name+"(String support_interface, Object[] detail, byte[] data)",
				"	{",
				"		this(support_interface, (AContext[])null, detail, data);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param support_interface",
				"	 *		the support interface this event should be reported against",
				"	 * @param context",
				"	 *		contextual information for this event",
				"	 */",
				"	public "+class_name+"(String support_interface, AContext[] context)",
				"	{",
				"		this(support_interface, context, (Object[])null, (byte[])null);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param support_interface",
				"	 *		the support interface this event should be reported against",
				"	 * @param context",
				"	 *		contextual information for this event",
				"	 * @param data",
				"	 *		The optional binary data associated with this event.  Could be in the",
				"	 *		clear or desensitized.  May be <code>null</code>.  Also see methods",
				"	 * 	<code>{@link AEventRecord#setData(byte[])}</code>, ",
				"	 * 	<code>{@link AEventRecord#setData(byte[], byte[])}</code>,",
				"	 * 	<code>{@link AEventRecord#setData(BinaryEventData)}</code>, and",
				"	 * 	<code>{@link AEventRecord#getData()}</code>.",
				"	 */",
				"	public "+class_name+"(String support_interface, AContext[] context, byte[] data)",
				"	{",
				"		this(support_interface, context, (Object[])null, data);",
				"	}",
				"",
				"	/**",
				"	 * Constructs a new instance of "+class_name+".",
				"	 * @param support_interface",
				"	 *		the support interface this event should be reported against",
				"	 * @param data",
				"	 *		The optional binary data associated with this event.  Could be in the",
				"	 *		clear or desensitized.  May be <code>null</code>.  Also see methods",
				"	 * 	<code>{@link AEventRecord#setData(byte[])}</code>, ",
				"	 * 	<code>{@link AEventRecord#setData(byte[], byte[])}</code>,",
				"	 * 	<code>{@link AEventRecord#setData(BinaryEventData)}</code>, and",
				"	 * 	<code>{@link AEventRecord#getData()}</code>.",
				"	 */",
				"	public "+class_name+"(String support_interface, byte[] data)",
				"	{",
				"		this(support_interface, (AContext[])null, (Object[])null, data);",
				"	}"
				]
		event_class.AppendText(content)

		content = \
			[
			"}"
			]
		event_class.AppendText(content)

#===========================================================================
#
# This class encapsulates the logic required to append blocks of textual
# content to a text file.
#
#===========================================================================
class FileWriter:

	#------------------------------------------------------------------------

	def __init__(this, filename):
		this.filename = filename
		
	#------------------------------------------------------------------------
	
	def AppendText(this, content):
		this.WriteText(content, append=1)

	#------------------------------------------------------------------------
	
	def WriteText(this, content, append=0):
		flags = "w"
		if append == 1:
			flags = "a"

		f = open(this.filename, flags)
		for line in content:
			if line is None:
				continue
			f.write(line+"\n")
		f.close()
		
#===========================================================================
#
# This class is used to hold hard coded info about the category hierarchy, 
# which scribes listen for which categories and which events are not yet
# used by the event recorder.  
#
# This is a nasty manual process, for now.
#
#===========================================================================
class ScribeCategoryMap:

	#------------------------------------------------------------------------
	
	def __init__(this):		
	
		# 
		# Python representation of the category hierarchy.
		# This is currently manually maintained.
		# So anyone who changes the categories had better change this too.
		#
		this.parent_child_map = \
		{
			"Activity":\
			{
				"CommandReceived":{},
				"Initialization":{},
				"MessageProcessing":\
				{
					"MessageUnpacking":{},
					"MessagePacking":{}
				},
				"TimerActivity":\
				{
					"TimerExpired":{}
				},
				"CommsActivity":\
				{
					"Connected":{},
					"Disconnected":\
					{
						"LocalDisconnected":{},
						"RemoteDisconnected":{}
					}
				}
			},
			"Authorization":\
			{
				"Approved":{},
				"Declined":{}
			},
			"SupportTeam":\
			{
				"GeneralSupportTeam":{},
				"MediaReplenishmentSupportTeam":{},
				"SuppliesSupportTeam":{},
				"SecuritySupportTeam":{}
			},
			"Operational":\
			{
				"OperationalIssue":
				{
					"ConfigurationError":{}
				},
				"OperationalState":{}
			},
			"Legacy":\
			{
				"LegacyTrace":\
				{
					"LegacyCryptoTrace":{}
				},
				"LegacyEventLog":\
				{
					"LegacyEventLogEvent":\
					{
						"SuppressCouldNotProcessMsg":{},
						"AlertUserOfDecline":{}
					},
					"LegacyEventLogMechanism":\
					{}
				},
				"LegacySupportFramework":\
				{}
			},
			"Severity":\
			{
				"Warning":{},
				"Informational":{},
				"Error":{}
			},
			"Systemic":\
			{
				"DatabaseError":{},
				"SystemicAlert":{},
				"SoftwareError":{},
				"SupportFrameworkError":{}
			}
		}
		
		#
		# Categories that scribes listen for
		# This is currently manually configured.
		# So anyone who changes the java scribes had better change this too.
		#
		this.scribes = \
				{
					#Categories the TraceScribe will log
					"Tracing"	:	\
					[
						"Activity",
						"Operational",
						"Systemic",
						"Declined",
						
						"Warning",
						"Error",
						
						"LegacyTrace",
						"LegacyEventLog"
					],

					#Categories the EventLogScribe Listens for
					"ELog"	:	\
					[
						"Systemic",
						"LegacyEventLogMechanism"
					],

					#Categories the SupportFrameworkScribe Listens for
					"Support"	:	\
					[
						"Operational"
					]
				}
				
		#
		# A list of events that are excluded from the event recorder
		# Also manually maintained, also need to be updated manually
		# as new areas of code are made ER aware.
		#
		this.excluded = \
		[
			"PostServiceStarted",
			"PostAppLauncherEntrypointNotFound",
			"PostAppLauncherLoadDllFailed",
			"PostAppLauncherUnexpectedError",
			"PostAppLauncherLoadJvmDllFailed",
			"PostAppLauncherFunctionNotFound",
			"PostAppLauncherCreateThreadFailed",
			"PostAppLauncherSeteventFailed",
			"PostAppLauncherJniCallFailed",
			"PostAppLauncherJavaClassNotFound",
			"PostAppLauncherJavaMethodNotFound",
			"PostAppLauncherJavaMethodCallFailed",
			"PostAppLauncherJavaExceptionThrown",
			"PostAppLauncherStartAppError",
			"PostAppLauncherServiceAssassinated",
			"PostAppLauncherLogFileError",
			"PostAppLauncherDebugKeyExists",
			"PerfExtDllOpened",
			"PerfExtDllClosed",
			"PerfExtFailedToAcquireMapMutex",
			"PerfExtFailedToAcquireRegistryMutex",
			"PerfExtForeignCountersRequested",
			"PerfExtFailedToAllocOidList",
			"PerfExtInvalidNumericObjectid"
		]
	
	#------------------------------------------------------------------------
	
	def getScribes(this,event):
		
		if event.GetEventName() in this.excluded:
			return "Event Log, Trace (legacy mechanism)"

		if len(event.GetCategories()) == 0:
			return "No scribes"
			
		result = []
		
		if this.isTracing(event.GetCategories()) > 0:
			result = result + ["Tracing"]
			
		if this.isEventLog(event.GetCategories()) > 0:
			result = result + ["Event Log"]
			
		if this.isSupport(event.GetCategories()) > 0:
			temp = "Support Framework "
			if event.GetEventId() <> event.GetSupportEventId():
				temp = temp + "(ID "+ str(event.GetSupportEventId()) +")"
			result = result + [temp]
		
		if len(result) == 0:
			return "Debug only"
		else:
			return string.join(result,', ')
		
	#------------------------------------------------------------------------

	def isTracing(this,categories):
		return this.checkCategories("Tracing",categories)

		
	#------------------------------------------------------------------------

	def isEventLog(this,categories):
		return this.checkCategories("ELog",categories)
		
	#------------------------------------------------------------------------

	def isSupport(this,categories):
		return this.checkCategories("Support",categories)
		
	#------------------------------------------------------------------------
	
	def checkCategories(this,scribe,categories):
		for event_category in categories:
			for scribe_category in this.scribes[scribe]:
				if this.checkCategoryRecursive(scribe_category,event_category,this.parent_child_map) >0:
					return 1
		
		return 0		
		
	#------------------------------------------------------------------------
	
	def checkCategoryRecursive(this,category,event_category,map):
		if category == event_category:
			return 1
		
		try:
		
			map = map[category]
			for c in map.keys():
				if this.checkCategoryRecursive(c,event_category,map) >0:
					return 1

		except KeyError:
			return 0
			
		return 0
