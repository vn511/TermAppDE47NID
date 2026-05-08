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

import os
import sys
import os.path
import fnmatch
import optparse
import re

################################################################################

class JavaMigrator:

	# Used to identify import statements. Group 1 == the package or class imported
	RE_IMPORT = re.compile("^\\s*import\\s+(\\S+?;)")

	# (regexp, replacement, description)
	# The current line (altered from the original in the order defined by this list)
	# is updated by replacing instances of regexp with replacement. If replacements
	# occur then description is added to the list of changes.
	RE_CHANGES = \
		[
		# Package renaming
		(re.compile("^(\\s*import\\s+)postilion\\.core\\.\\tranmgr\\."), "\\g<1>postilion.realtime.apps.tranmgr.", "import statement references postilion.core.tranmgr"),
		(re.compile("^(\\s*import\\s+)postilion\\.core\\."), "\\g<1>postilion.realtime.sdk.", "import statement references postilion.core"),
		(re.compile("postilion\\.core\\.tranmgr\\."), "postilion.realtime.apps.tranmgr", "import statement references postilion.core.tranmgr"),
		(re.compile("postilion\\.core\\."), "postilion.realtime.sdk.", "import statement references postilion.core"),

		# JdbcUtils
		(re.compile("^(\\s*import\\s+)postilion\\.realtime\\.sdk\\.util\\.JdbcUtils"), "\\g<1>postilion.realtime.sdk.jdbc.JdbcManager", "import statement references postilion.realtime.sdk.util.JdbcUtils"),
		(re.compile("JdbcUtils\\."), "JdbcManager.", "JdbcUtils replaced with JdbcManager"),
		(re.compile("JdbcManager\\.commitAndClose"), "JdbcManager.commit", "JdbcUtils.commitAndClose() replaced with JdbcManager.commit()"),
		(re.compile("JdbcManager\\.getConnection"), "JdbcManager.getDefaultConnection", "JdbcUtils.getConnection() replaced with JdbcManager.getDefaultConnection()"),

		# Java 'enum' keyword
		(re.compile("Enumeration\\s*\\enum[\\s+=]"), "Enumeration enumeration ", "Use of keyword 'enum' as variable name replaced with 'enumeration'"),
		(re.compile("\\benum\\.hasMoreElements"), "enumeration.hasMoreElements", "enum.hasMoreElements() replaced with enumeration.hasMoreElements()"),
		(re.compile("\\benum\\.nextElement"), "enumeration.nextElement", "enum.nextElement() replaced with enumeration.nextElement()"),

		# Java 'assert' keyword
		(re.compile("\\bassert(\\s*)\\("), "enforce(", "Use of keyword 'assert' as method name replaced with 'enforce'"),

		# Node SDK
		(re.compile("IInterchange"), "AInterchangeDriverEnvironment", "Use of IInterchange replaced with AInterchangeDriverEnvironment"),
		(re.compile("interchange\\.loadSinkNodeKey"), "interchange.loadSinkNodeKwp", "IInterchange.loadSinkNodeKey replaced with AInterchangeEnvironment.loadSinkNodeKwp"),
		(re.compile("interchange\\.loadSourceNodeKey"), "interchange.loadSourceNodeKwp", "IInterchange.loadSourceNodeKey replaced with AInterchangeEnvironment.loadSourceNodeKwp"),
		(re.compile("interchange\\.generateSourceNodeKey"), "interchange.generateSourceNodeKwp", "IInterchange.generateSourceNodeKey replaced with AInterchangeEnvironment.generateSourceNodeKwp"),
		(re.compile("determineId\\s*\\(\\s*IEndpoint"), "determineId(APosEntityEnvironment env, IEndpoint", "determineId(IEndpoint) overloaded method updated"),
		(re.compile("determineId\\s*\\(\\s*IMessage"), "determineId(APosEntityEnvironment env, IMessage", "determineId(IMessage) overloaded method updated"),
		(re.compile("determineId\\s*\\(\\s*Iso8583Post"), "determineId(APosEntityEnvironment env, Iso8583Post", "determineId(Iso8583Post) overloaded method updated"),

		# Convert SDK
		(re.compile("Convert\\.fromHexDataToBinData"), "Transform.fromHexDataToBinData", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromBinDataToHexData"), "Transform.fromBinDataToHexData", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromHexToBin"), "Transform.fromHexToBin", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromBinToHex"), "Transform.fromBinToHex", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromPexDataToBinData"), "Transform.fromPexDataToBinData", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromBinDataToPexData"), "Transform.fromBinDataToPexData", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromPexToBin"), "Transform.fromPexToBin", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromBinToPex"), "Transform.fromBinToPex", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromAsciiDataToEbcdicData"), "Transform.fromAsciiDataToEbcdicData", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromEbcdicDataToAsciiData"), "Transform.fromEbcdicDataToAsciiData", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromAsciiToEbcdic"), "Transform.fromAsciiToEbcdic", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromEbcdicToAscii"), "Transform.fromEbcdicToAscii", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.fromLongToString"), "AmountFormat.toString", "Convert.fromLongToString class is replaced with AmountFormat.toString"),
		(re.compile("Convert\\.fromDoubleToUnsignedLongString"), "AmountFormat.toString", "Convert.fromDoubleToUnsignedLongString is replaced with AmountFormat.toString"),
		(re.compile("Convert\\.fromDoubleToString"), "AmountFormat.toString", "Convert.fromDoubleToString is replaced with AmountFormat.toString"),
		(re.compile("Convert\\.fromDataToStringHexDump"), "Format.toHexDump", "Convert class is replaced with Format"),
		(re.compile("Convert\\.toStackBackTrace"), "Format.toStackBackTrace", "Convert class is replaced with Format"),
		(re.compile("Convert\\.getString"), "Transform.getString", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.toStringHexDump"), "Format.toHexDump", "Convert class is replaced with Transform"),
		(re.compile("Convert\\.resize"), "Pack.resize", "Convert class is replaced with Pack"),
		(re.compile("Convert\\.split"), "Pack.split", "Convert class is replaced with Pack"),

		# util package
		(re.compile("PersistentTimedHashtable\\.TableDescription"), "BackingTableDescription", "Updated use of PersistentTimedHashtable.TableDescription"),
		
		# env package
		(re.compile("SystemProperties\\.getPostilionDirectory"), "Shell.getPostilionDirectory", "Replaced SystemProperties.getPostilionDirectory() with Shell.getPostilionDirectory()"),
	
		# extract package	
		(re.compile("IReconEntity"), "AReconEntityProxy", "Use of IReconEntity replaced with AReconEntityProxy"),
		(re.compile("ITran"), "ATranProxy", "Use of ITran replaced with ATranProxy"),
		(re.compile("IBatch"), "ABatchProxy", "Use of IBatch replaced with ABatchProxy"),
	
		# xml package
		(re.compile("XmlObjectFactory\\.createObject"), "XmlObjectFactory.fromXml", "Replaced XmlObjectFactory.createObject() with XmlObjectFactory.fromXml()"),

		# Microsoft Registry implementation
		(re.compile("com\\.ms\\.wfc\\.app\\.RegistryKey"), "RegistryKey", "Corrected use of Microsoft Registry implementation"),
		(re.compile("com\\.ms\\.lang\\.RegKey"), "RegistryKey", "Corrected use of Microsoft Registry implementation"),
		(re.compile("com\\.ms\\.lang\\.RegKeyException"), "RegistryException", "Corrected use of Microsoft Registry implementation"),
		
		# TranState was deleted (TranProxyImpl.State replaces it and has the same interface). And the constant
		# inner classes in TranProxyImpl have been moved up to ATranProxy.
		(re.compile("TranState\\."), "ATranProxy.State.", "Corrected use of deleted TranState class"),
		(re.compile("TranProxyImpl\\.AbortReason"), "ATranProxy.AbortReason", "Corrected use of TranProxyImpl.AbortReason class"),
		(re.compile("TranProxyImpl\\.DraftCapture"), "ATranProxy.DraftCapture", "Corrected use of TranProxyImpl.DraftCapture class"),
		(re.compile("TranProxyImpl\\.StandIn"), "ATranProxy.StandIn", "Corrected use of TranProxyImpl.StandIn class")
		]

	# (regexp, description)
	# If regexp matches the current line (unaltered from original input file) then
	# description is added to the list of suggestions.
	RE_SUGGESTIONS = \
		[
		(re.compile("Log\\.reportEvent"), "Log class usage, update to use the EventRecorder"),
		(re.compile("MessageLibrary\\."), "MessageLibrary class usage, update to use AEventRecord classes"),
		(re.compile("Support\\.log"), "Support class usage, update to use the EventRecorder"),
		(re.compile("Support\\.close"), "Support class usage, update to use the EventRecorder"),
		(re.compile("InterchangeSupport\\.log"), "InterchangeSupport class usage, update to use the EventRecorder"),
		(re.compile("InterchangeSupport\\.close"), "InterchangeSupport class usage, update to use the EventRecorder"),
		(re.compile("PosEntitySupport\\.log"), "PosEntitySupport class usage, update to use the EventRecorder"),
		(re.compile("PosEntitySupport\\.close"), "PosEntitySupport class usage, update to use the EventRecorder"),
		(re.compile("import\\s+com\\.\\ms\\.service\\."), "Use of com.ms.service package, consider ServiceApp"),
		(re.compile("import\\s+com\\.\\ms\\.dll\\."), "Remove use of com.ms package"),
		(re.compile("import\\s+com\\.\\ms\\.lang\\."), "Remove use of com.ms package"),
		(re.compile("import\\s+com\\.\\ms\\.win32\\."), "Remove use of com.ms package"),
		(re.compile("import\\s+com\\.\\ms\\.util\\."), "Remove use of com.ms package"),
		(re.compile("SystemVersionManager\\s*\\.\\s*getVMVersion"), "Use of SystemVersionManager.getVMVersion(), use 'java.vm.version' system property"),
		(re.compile("IInterchangeDriver"), "Use of IInterchangeDriver, update to use AInterchangeDriver"),
		(re.compile("IInterchangeDriver8583"), "Use of IInterchangeDriver, update to use AInterchangeDriver8583"),
		(re.compile("interchange\\.generateSourceNodeKey"), "generateSourceNodeKey no longer returns a boolean, check usage"),
		(re.compile("IPosEntityEmulator"), "Use of IPosEntityEmulator, update to use APosEntityEmulator"),
		(re.compile("IPosEntity"), "Use of IPosEntityEmulator, update to use APosEntity"),
		(re.compile("LU62\\."), "Use of LU62 (SNA), unsupported comms protocol"),
		(re.compile("LU62Client"), "Use of LU62 (SNA), unsupported comms protocol"),
		(re.compile("LU62Server"), "Use of LU62 (SNA), unsupported comms protocol"),
		(re.compile("NetBIOSClient"), "Use of NetBIOS, unsupported comms protocol"),
		(re.compile("NetBIOSServer"), "Use of NetBIOS, unsupported comms protocol"),
		(re.compile("IDea1Key"), "Use of IDea1Key, migrate to new crypto API"),
		(re.compile("IDea2Key"), "Use of IDea2Key, remove"),
		(re.compile("prepareStatement"), "Use of prepared statement, consider a stored procedure"),
		(re.compile("createStatement"), "Use of created statement, consider a stored procedure"),
		(re.compile("jdbc:odbc:"), "Possible use of 'jdbc:odbc:' prefix, remove"),
		(re.compile("@dll\\."), "Possible use of J/Direct @dll directive, migrate to JNI"),
		(re.compile("VectorSort\\s*\\.\\s*\\sort"), "Use of VectorSort, replace with java.util.Collections.sort()"),
		(re.compile("implements\\s+.*?Comparison"), "Implementation of Comparison, migrate to java.util.Collections.sort()"),
		(re.compile("com\\.ms\\.wfc\\.io\\.File"), "Use of com.ms.wfc.io.File, replace with java.io.File"),
		(re.compile("com\\.ms\\.util\\.EventLog"), "Use of com.ms.util.EventLog, replace with postilion.realtime.sdk.util.PortableEventLog"),
		(re.compile("Kernel32\\s*\\.\\s*\\GetTickCount"), "Use of Kernel32.GetTickCount(), replace with System.currentTimeMillis()"),
		(re.compile("Kernel32\\s*\\.\\s*\\Sleep"), "Use of Kernel32.Sleep(), replace with Thread.sleep()"),
		(re.compile("SystemX\\s*\\.\\s*\\gc"), "Use of SystemX.gc(), replace with System.gc()"),
		(re.compile("CacheLoader\\.ICachedObject"), "Use of CacheLoader class (or ICachedObject interface). Use ConfigManager instead."),
		(re.compile("Convert\\."), "Use import postilion.realtime.sdk.util.Convert"),
		]

	# (regexp, package_or_class)
	# If regexp matches the current line (unaltered from original input file) then
	# package_or_class is imported. Duplicate imports are handled correctly.
	RE_ADDITIONAL_IMPORTS = \
		[
		(re.compile("JdbcUtils\\."), "postilion.realtime.sdk.jdbc.JdbcManager"),
		(re.compile("JdbcQueryRetryManager\\."), "postilion.realtime.sdk.jdbc.JdbcQueryRetryManager"),
		(re.compile("JdbcEnumeration\\."), "postilion.realtime.sdk.jdbc.JdbcEnumeration"),
		(re.compile("SystemProperties\\.getPostilionDirectory"), "postilion.realtime.sdk.env.Shell"),
		(re.compile("RegistryKey"), "postilion.realtime.sdk.util.win32.RegistryKey"),
		(re.compile("RegistryException"), "postilion.realtime.sdk.util.win32.RegistryException"),
		# Formatter import ambiguity
		(re.compile("Formatter"), "postilion.realtime.sdk.message.bitmap.Formatter"),
		# Queue import ambiguity
		(re.compile("Queue"), "postilion.realtime.sdk.util.Queue")
		]

	#---------------------------------------------------------------------------#
	def __init__(this, source_file, options):
		this.source_file = source_file
		this.options = options
		this.imports = {}
		this.imports_last_at = 1
		this.changes = []
		this.new_imports = []
		this.suggestions = []
		this.linenum = 1

	#---------------------------------------------------------------------------#
	def recordChange(this, change):
		this.changes.append((this.linenum+len(this.new_imports), change))

	#---------------------------------------------------------------------------#
	def addSuggestion(this, suggestion):
		this.suggestions.append((this.linenum, suggestion))

	#---------------------------------------------------------------------------#
	def makeChanges(this, line):
		newline = line
		for (regexp, replacement, description) in JavaMigrator.RE_CHANGES:
			(newline, num_replacements) = regexp.subn(replacement, newline)
			if (num_replacements > 0):
				this.recordChange(description)
		return newline

	#---------------------------------------------------------------------------#
	def checkImports(this, line):
		for (regexp, package) in JavaMigrator.RE_ADDITIONAL_IMPORTS:
			if (regexp.search(line) is not None):
				if (this.addImport(package)):
					this.recordChange("Added import for "+package)

	#---------------------------------------------------------------------------#
	def checkSuggestions(this, line):
		for (regexp, description) in JavaMigrator.RE_SUGGESTIONS:
			if (regexp.search(line) is not None):
				this.addSuggestion(description)

	#---------------------------------------------------------------------------#
	def getImports(this, lines):
		ln = 1
		for line in lines:
			m = JavaMigrator.RE_IMPORT.search(line)
			if (m is not None):
				this.imports[m.group(1)] = True
				this.imports_last_at = ln
			ln = ln + 1

	#---------------------------------------------------------------------------#
	def addImport(this, package):
		if (not this.imports.has_key(package)):
			this.new_imports.append(package)
			this.imports[package] = True
			return True
		return False

	#---------------------------------------------------------------------------#
	def getChangeCount(this):
		return len(this.changes)
	
	#---------------------------------------------------------------------------#
	def getSuggestionCount(this):
		return len(this.suggestions)

	#---------------------------------------------------------------------------#
	def writeChanges(this, newlines):
		f = open(this.source_file, "w")
		for line in newlines:
			f.write(line)
		f.close()
		
	#---------------------------------------------------------------------------#
	def process(this):
		print "%s: " % (this.source_file)
		f = open(this.source_file, "r")
		lines = f.readlines()
		f.close()
		
		this.getImports(lines)
		
		newlines = []
		for line in lines:
			newline = line
			this.checkImports(newline)
			this.checkSuggestions(newline)
			newline = this.makeChanges(newline)
			this.linenum = this.linenum + 1
			newlines.append(newline)

		for package in this.new_imports:
			newlines.insert(this.imports_last_at, "import "+package+";\n")
		
		summary = ""
		if (this.options.report):
			for (linenum,change) in this.changes:
				print "  Line %d, Changed: %s" % (linenum, change)
			if (len(this.changes) > 0):
				summary = "%d change(s)" % (len(this.changes))
		for (linenum,suggestion) in this.suggestions:
			print "  Line %d, Suggest: %s" % (linenum, suggestion)
		if (len(this.suggestions) > 0):
			if (summary != ""):
				summary = summary + ", "
			summary = summary + "%d suggestions(s)" % (len(this.suggestions))
		if (summary != ""):
			print "  "+summary

		if (this.options.update):
# Unimplemented
#			if (this.options.p4_edit):
#				# p4 edit this.source_file
#				pass
			this.writeChanges(newlines)
			pass

################################################################################
			
#
# Initialize and parse command line parameters
#
usage = "usage: %prog [options] {dir}+"
parser = optparse.OptionParser(usage)
#parser.add_option("-v", "--verbose", dest="verbose", default=False, help="verbose")
parser.add_option("-r", "--report", action="store_true", dest="report", default=False, help="Report changes")
parser.add_option("-u", "--update", action="store_true", dest="update", default=False, help="Make changes")
# Unimplemented
#parser.add_option("-e", "--p4-edit", action="store_true", dest="p4_edit", default=True, help="p4 edit files when making changes")

(options, base_dirs) = parser.parse_args()

if not (options.report or options.update):
	options.report = True 

if (len(base_dirs) == 0):
	parser.print_help()
	sys.exit(0)

#
# Build a list of all source files to process
#
source_files = []
for base_dir in base_dirs:
	if (os.path.isfile(base_dir)):
		source_files.append(base_dir)
	else:
		for (root, dirs, files) in os.walk(base_dir):
			for file in files:
				if (fnmatch.fnmatch(file, "*.java")):
					source_files.append(os.path.join(root, file))

print "Found %d Java source file(s)" % (len(source_files))

#
# Process each source file
#
change_count = 0
suggestion_count = 0
for source_file in source_files:
	jm = JavaMigrator(source_file, options)
	jm.process()
	change_count = change_count + jm.getChangeCount()
	suggestion_count = suggestion_count + jm.getSuggestionCount()

print "---------"
print "Processed %d file(s): %d change(s), %d suggestion(s)" % (len(source_files), change_count, suggestion_count)
