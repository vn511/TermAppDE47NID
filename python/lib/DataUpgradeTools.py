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
import string
import re
import tempfile
import TSQLParser
import TSQLParserTools
import SQLServerObjects
import Shell

class Preprocessor:
	SECTION_BEGIN 			= "BEGIN(_UPGRADE_STEP)?( DATASOURCE\((\S+)\))?( VERSION\((\S+)\))?"
	SECTION_DUPLICATE 	= "DUPLICATE\s+(\S+)\s+AS\s+(\S+)"
	SECTION_CONDITION 	= "CONDITION\s*(NOT)?"
	SECTION_INSTALL 		= "INSTALL"
	SECTION_ROLLBACK 		= "ROLLBACK"
	SECTION_UNINSTALL		= "UNINSTALL"
	SECTION_END 			= "END(_UPGRADE_STEP)?"
	
	SECTION_PATTERNS = \
		[
		SECTION_BEGIN,
		SECTION_DUPLICATE,
		SECTION_CONDITION,
		SECTION_INSTALL,
		SECTION_ROLLBACK,
		SECTION_UNINSTALL,
		SECTION_END
		]

	KEY_DUPLICATE 		= "DUPLICATE"
	KEY_CONDITION 		= "CONDITION"
	KEY_INSTALL 		= "INSTALL"
	KEY_ROLLBACK 		= "ROLLBACK"
	KEY_UNINSTALL		= "UNINSTALL"

	SECTION_KEYS = \
		[
		KEY_CONDITION,
		KEY_DUPLICATE,
		KEY_INSTALL,
		KEY_ROLLBACK,
		KEY_UNINSTALL
		]

	#---------------------------------------------------------------------------
	def __init__(this, id=20000, group="DATA_UPGRADE"):
		this.section_pattern = None
		
		#
		# This structure will be populated with a list of entries which define
		# each upgrade step. Each entry will be a dictionary with a key for 
		# each section. The absence of a key indicates that the preprocessor 
		# command was not present for that upgrade step.
		#
		this.upgrade_steps = []
		
		# Intermediate state variables used during the processing
		this.upgrade_step = {}
		this.section = None
		
		this.id = id
		this.group = group
		
		this.converted_tsql = None
		this.converted_plsql = None
		this.converted_db2sql = None
		this.converted_db2400sql = None
		
		# Set up some precompiled regexp's for speed
		this.section_patterns = {}
		for pattern in Preprocessor.SECTION_PATTERNS:
			this.section_patterns[pattern] = re.compile('^--\['+pattern+'\]')
			
		this.warnings = []	
			
	#---------------------------------------------------------------------------
	def processLine(this, line):
		for pattern in Preprocessor.SECTION_PATTERNS:
			match = this.section_patterns[pattern].search(line)
			if (match is not None):
				this.section_pattern = pattern
				
				if (pattern == Preprocessor.SECTION_BEGIN):
					if (string.find(line, "DATASOURCE") <> -1):
						datasource = match.group(3)
						this.upgrade_step["Datasource"] = datasource
					if (string.find(line, "VERSION") <> -1):
						version = match.group(5)
						this.upgrade_step["Version"] = version
				elif (pattern == Preprocessor.SECTION_DUPLICATE):
					orig_table_name = match.group(1)
					dup_table_name = match.group(2)
					this.section = DuplicateSection(orig_table_name, dup_table_name)
					this.upgrade_step[Preprocessor.KEY_DUPLICATE] = this.section
				elif (pattern == Preprocessor.SECTION_CONDITION):
					if (string.find(line, "NOT") <> -1):
						this.section = ConditionSection("NOT")
					else:
						this.section = ConditionSection()
					this.upgrade_step[Preprocessor.KEY_CONDITION] = this.section
				elif (pattern == Preprocessor.SECTION_INSTALL):
					this.section = InstallSection()
					this.upgrade_step[Preprocessor.KEY_INSTALL] = this.section
				elif (pattern == Preprocessor.SECTION_ROLLBACK):
					this.section = RollbackSection()
					this.upgrade_step[Preprocessor.KEY_ROLLBACK] = this.section
				elif (pattern == Preprocessor.KEY_UNINSTALL):
					this.section = UninstallSection()
					this.upgrade_step[Preprocessor.KEY_UNINSTALL] = this.section
				elif (pattern == Preprocessor.SECTION_END):
					this.upgrade_steps.append(this.upgrade_step)
					this.upgrade_step = {}
					this.section = None
				return

		# If we made it this far then we didn't match any of the patterns
		# and this represents SQL code.
		if (this.section is None):
			# We're not inside a section. This is something between upgrade definitions
			# so discard it.
			return
			
		stripped_line = line.strip()
		if (stripped_line != ""):
			this.section.addRawSQL(stripped_line)

	#---------------------------------------------------------------------------
	def processFile(this, filename):
		file = open(filename, "r")
		for line in file.readlines():
			this.processLine(line)
		file.close()
		
	#---------------------------------------------------------------------------
	def dump(this):
		for step in this.upgrade_steps:
			for section in Preprocessor.SECTION_KEYS:
				if (step.has_key(section)):
					print step[section]
		print str(len(this.upgrade_steps)) + " step(s)"
		
	#---------------------------------------------------------------------------
	def parseRawSQL(this, sql):
		(sql_file, sql_file_name) = tempfile.mkstemp(".sql", "rtfw", ".", True)
		
		try:
			try:
				os.write(sql_file, string.join(sql,"\n"))
				
				parser = TSQLParser.TSQLParser()
				object_map = parser.parseSQLFile(sql_file_name)
				
				indep_stmts = object_map[TSQLParser.TSQLParser.OBJ_ANONYMOUS_BLOCKS]
				
				assert(len(indep_stmts) == 1)
				assert(isinstance(indep_stmts[0], SQLServerObjects.AnonymousBlock))
				
				stmts = indep_stmts[0].getStatements()
				
				if (len(stmts) <> 1):
					raise "May only have 1 statement per block"
				
				for warning in parser.getWarnings():
					this.warnings.append(warning)
				
				return stmts[0]
			except Exception, e:
				for i in range(len(sql)):
					print (str(i+1)+'>').ljust(5) + sql[i]
				raise e
		finally:
			os.close(sql_file)
			os.unlink(sql_file_name)
			
	#---------------------------------------------------------------------------
	def getNextID(this):
		next_id = this.id
		this.id = this.id + 1
		return next_id
		
	#---------------------------------------------------------------------------
	def convert(this):
	
		sql_str = ""
		upgrade_tsql = []
		upgrade_plsql = []
		upgrade_db2sql = []
		upgrade_db2400sql = []
		for step in this.upgrade_steps:
			#
			# Upgrade step begins
			#
			id = this.getNextID()

			header_str = "--[BEGIN OBJECT: NAME(dug_"+str(id)+") GROUP("+this.group+") TYPE(DATA) ID("+str(id)+")"
			
			if step.has_key("Datasource"):
				header_str += " DATASOURCE("+step["Datasource"]+")"

			if step.has_key("Version"):
				header_str += " VERSION("+step["Version"]+")"

			header_str += "]--"
			
			obj_header = TSQLParserTools.RightPad(header_str, 80, "-")
			upgrade_tsql.append(obj_header)
			upgrade_plsql.append(obj_header)
			upgrade_db2sql.append(obj_header)
			upgrade_db2400sql.append(obj_header)

			#
			# Process the sections within the current step
			#
			for section in Preprocessor.SECTION_KEYS:
				if (step.has_key(section)):
					section_header = TSQLParserTools.RightPad("--[BEGIN "+step[section].getTag()+"]", 80, "-")
					
					upgrade_tsql.append(section_header)
					upgrade_plsql.append(section_header)
					upgrade_db2sql.append(section_header)
					upgrade_db2400sql.append(section_header)

					sql_stmt = this.parseRawSQL(step[section].getRawSQL())
					
					tsql_str = string.split(sql_stmt.toTSQLString(), "\n")
					plsql_str = string.split(sql_stmt.toPLSQLString(), "\n")
					db2sql_str = string.split(sql_stmt.toDB2String(), "\n")
					db2400sql_str = string.split(sql_stmt.toDB2400String(), "\n")

					upgrade_tsql.append(tsql_str)
					upgrade_plsql.append(plsql_str)
					upgrade_db2sql.append(db2sql_str)
					upgrade_db2400sql.append(db2400sql_str)

					section_trailer = TSQLParserTools.RightPad(TSQLParserTools.RightPad("--[END "+step[section].getTag()+"]", 58, "-"), 80, "-")
					
					upgrade_tsql.append(section_trailer)
					upgrade_plsql.append(section_trailer)
					upgrade_db2sql.append(section_trailer)
					upgrade_db2400sql.append(section_trailer)

			#
			# Upgrade step ends
			#
			obj_trailer = ["--[END OBJECT: ID("+str(id)+")]--", ""]
			upgrade_tsql.append(obj_trailer)
			upgrade_plsql.append(obj_trailer)
			upgrade_db2sql.append(obj_trailer)
			upgrade_db2400sql.append(obj_trailer)

		this.converted_tsql = TSQLParserTools.Coalesce(upgrade_tsql)
		this.converted_plsql = TSQLParserTools.Coalesce(upgrade_plsql)
		this.converted_db2sql = TSQLParserTools.Coalesce(upgrade_db2sql)
		this.converted_db2400sql = TSQLParserTools.Coalesce(upgrade_db2400sql)

	#---------------------------------------------------------------------------
	def toTSQLLines(this):
		if (this.converted_tsql is None):
			this.convert()
		return this.converted_tsql

	#---------------------------------------------------------------------------
	def toPLSQLLines(this):
		if (this.converted_plsql is None):
			this.convert()
		return this.converted_plsql

	#---------------------------------------------------------------------------
	def toDB2SQLLines(this):
		if (this.converted_db2sql is None):
			this.convert()
		return this.converted_db2sql

	#---------------------------------------------------------------------------
	def toDB2400SQLLines(this):
		if (this.converted_db2400sql is None):
			this.convert()
		return this.converted_db2400sql

	#---------------------------------------------------------------------------
	def getWarnings(this):
		return this.warnings

#==============================================================================

class AbstractSection:
	#---------------------------------------------------------------------------
	def __init__(this):
		this.sql_steps = []
		this.sql_block = None
	
	#---------------------------------------------------------------------------
	def addRawSQL(this, line):
		this.sql_steps.append(line)
		
	#---------------------------------------------------------------------------
	def setParsedSQL(this, block):
		this.sql_block = block

	#---------------------------------------------------------------------------
	def getRawSQL(this):
		return this.sql_steps

	#---------------------------------------------------------------------------
	def getSQLBlock(this):
		return this.sql_block

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return this.getSQLBlock().toTSQLString(tabcount)

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return this.getName()+":\n\t"+this.getSQLBlock().toPLSQLString(tabcount)

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return this.getName()+":\n\t"+this.getSQLBlock().toDB2String(tabcount)

	#---------------------------------------------------------------------------
	def toDB2400String(this, tabcount=1):
		return this.getName()+":\n\t"+this.getSQLBlock().toDB2400String(tabcount)

	#---------------------------------------------------------------------------
	def getName(this):
		raise "Unimplemented abstract method called: "+this.__class__.__name__+".getName()"

	#---------------------------------------------------------------------------
	def getTag(this):
		raise "Unimplemented abstract method called: "+this.__class__.__name__+".getTag()"

	#---------------------------------------------------------------------------
	def __str__(this):
		return this.getName()+":\n\t"+string.join(this.getRawSQL(), "\n\t")

#==============================================================================

class DuplicateSection(AbstractSection):
	#---------------------------------------------------------------------------
	def __init__(this, orig_table_name, dup_table_name):
		AbstractSection.__init__(this)
		this.orig_table_name = orig_table_name
		this.dup_table_name = dup_table_name

	#---------------------------------------------------------------------------
	def getName(this):
		return "DuplicateSection"

	#---------------------------------------------------------------------------
	def getTag(this):
		return "DUPLICATE ("+this.orig_table_name+") AS ("+this.dup_table_name+")"

	#---------------------------------------------------------------------------
	def __str__(this):
		return "DuplicateSection: "+this.orig_table_name+" --> "+this.dup_table_name+"\n\t"+string.join(this.getRawSQL(), "\n\t")

#==============================================================================

class ConditionSection(AbstractSection):
	#---------------------------------------------------------------------------
	def __init__(this, qualifier=None):
		AbstractSection.__init__(this)
		this.qualifier = ""
		if qualifier <> None:
			this.qualifier = " "+qualifier

	#---------------------------------------------------------------------------
	def __getRawSQL(this):
		sql = AbstractSection.getRawSQL(this)
		new_sql = \
			[
			"DECLARE @condition INT",
			sql
			]
		return TSQLParserTools.Coalesce(new_sql)

	#---------------------------------------------------------------------------
	def getName(this):
		return "ConditionSection"

	#---------------------------------------------------------------------------
	def getTag(this):
		return "CONDITION"+this.qualifier

#==============================================================================

class InstallSection(AbstractSection):
	#---------------------------------------------------------------------------
	def __init__(this):
		AbstractSection.__init__(this)

	#---------------------------------------------------------------------------
	def __getRawSQL(this):
		sql = AbstractSection.getRawSQL(this)
		exec_stmts = \
			[
			"EXEC ur_add_sql_statement @install_stmt OUTPUT, '"+sql[0].replace("'","''")+"'"
			]
		for line in sql[1:]:
			exec_stmts.append("EXEC ur_add_sql_fragment @install_stmt OUTPUT, '"+line.replace("'","''")+"'")
		new_sql = \
			[
			exec_stmts,
			sql
			]
		return TSQLParserTools.Coalesce(new_sql)
		
	#---------------------------------------------------------------------------
	def getName(this):
		return "InstallSection"

	#---------------------------------------------------------------------------
	def getTag(this):
		return "INSTALL"

#==============================================================================

class RollbackSection(AbstractSection):
	#---------------------------------------------------------------------------
	def __init__(this):
		AbstractSection.__init__(this)

	#---------------------------------------------------------------------------
	def __getRawSQL(this):
		sql = AbstractSection.getRawSQL(this)
		exec_stmts = \
			[
			"EXEC ur_add_sql_statement @rollback_stmt OUTPUT, '"+sql[0].replace("'","''")+"'"
			]
		for line in sql[1:]:
			exec_stmts.append("EXEC ur_add_sql_fragment @rollback_stmt OUTPUT, '"+line.replace("'","''")+"'")
		return TSQLParserTools.Coalesce(exec_stmts)
		
	#---------------------------------------------------------------------------
	def getName(this):
		return "RollbackSection"

	#---------------------------------------------------------------------------
	def getTag(this):
		return "ROLLBACK"

#==============================================================================

class UninstallSection(AbstractSection):
	#---------------------------------------------------------------------------
	def __init__(this):
		AbstractSection.__init__(this)

	#---------------------------------------------------------------------------
	def __getRawSQL(this):
		sql = AbstractSection.getRawSQL(this)
		exec_stmts = \
			[
			"EXEC ur_add_sql_statement @uninstall_stmt OUTPUT, '"+sql[0].replace("'","''")+"'"
			]
		for line in sql[1:]:
			exec_stmts.append("EXEC ur_add_sql_fragment @uninstall_stmt OUTPUT, '"+line.replace("'","''")+"'")
		return TSQLParserTools.Coalesce(exec_stmts)
		
	#---------------------------------------------------------------------------
	def getName(this):
		return "UninstallSection"

	#---------------------------------------------------------------------------
	def getTag(this):
		return "UNINSTALL"

