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

import string
import sys
import os.path
import re
import time
import types
import TSQLParser
import SQLServerObjects
import TSQLParserTools

#
# Templates for stored procedure names.
# <<xxx>> is substituted as follows:
#
#	GROUP = config[CFG_GROUP_NAME] (the name of the group of tables involved)
#	TABLE = The specific table's short synonym, or the table name if it is None
#
# Other terminology:
#
#	Partition:				A logical range of rows. 
#								For SQL Server this maps to an underlying table.
#								For Oracle this maps to a table partition.
#	Current Partition:	The 'partition' number rows are currently being written 
#                       to.
#	Pending Partition:	The next 'partition' number rows will be written to.
# 	Exploded Table:		A participating table containing multiple rows for each 
#                       row in the 'grand scheme of things'. These tables have 
#                       an identity column which must be reseeded when a new 
#                       table is created, and which means our view over the 
#                       current table can only span one table at a time.
#
PROC_GET_PARTITION_SIZE					= "<<GROUP>>_get_partition_size"
PROC_GET_CURRENT_PARTITION_INFO		= "<<GROUP>>_get_partition_info"
PROC_GET_CURRENT_PARTITION				= "<<GROUP>>_get_current_partition"
PROC_GET_PENDING_PARTITION				= "<<GROUP>>_get_pending_partition"
PROC_GET_PARTITION_BY_ROW				= "<<GROUP>>_get_partition_by_row"
PROC_CREATE_SPECIFIC_TABLE				= "<<GROUP>>_create_<<TABLE>>"
PROC_CREATE_SPECIFIC_TRIGGERS			= "<<GROUP>>_create_<<TABLE>>_triggers"
PROC_CREATE_PARTITION					= "<<GROUP>>_create_partition"
PROC_CREATE_PARTITION_TABLES			= "<<GROUP>>_create_partition_tables"
PROC_CREATE_PARTITION_PROCS			= "<<GROUP>>_create_partition_procs"
PROC_ADD_PARTITION_CONSTRAINTS		= "<<GROUP>>_add_constraints"
PROC_DROP_PARTITION						= "<<GROUP>>_drop_partition"

PROC_CREATE_PENDING						= "<<GROUP>>_create_pending"
PROC_PREPARE_PENDING						= "<<GROUP>>_prepare_pending"
PROC_ACTIVATE_PENDING					= "<<GROUP>>_activate_pending"

PROC_REFRESH_GLOBAL_VIEWS				= "<<GROUP>>_refresh_global_views"
PROC_REFRESH_STD_CURRENT_VIEWS		= "<<GROUP>>_refresh_current_views"
PROC_REFRESH_IDENTITY_CURRENT_VIEWS	= "<<GROUP>>_refresh_current_id_views"
PROC_REFRESH_ALL_VIEWS					= "<<GROUP>>_refresh_all_views"

#
# Expired uses a DATETIME, Aged converts a number of hours into a DATETIME
#
PROC_DROP_EXPIRED_TABLES				= "<<GROUP>>_drop_expired_tables"
PROC_DROP_AGED_TABLES					= "<<GROUP>>_drop_aged_tables"
PROC_DROP_MARKED_TABLES					= "<<GROUP>>_drop_marked_tables"

PROC_MANUAL_DROP_ALL						= "<<GROUP>>_manual_drop_all"
PROC_MANUAL_RESET							= "<<GROUP>>_manual_reset"
PROC_MANUAL_REFRESH							= "<<GROUP>>_manual_refresh"

#
# Config key constants into config
#
CFG_GROUP_NAME 							= "GroupName"
CFG_TABLES		 							= "Tables"
CFG_TRIGGERS	 							= "Triggers"
CFG_PRIMARY_TABLE							= "PrimaryTable"
CFG_PART_SIZE_PROP						= "PartitionSizeProperty"
CFG_DEFAULT_PART_SIZE					= "DefaultPartitionSize"
CFG_SMALL_PART_SIZE						= "SmallPartitionSize"
CFG_INPUT_DIR								= "InputDir"
CFG_SQL_OUTPUT_DIR						= "SQLOutputDir"
CFG_JAVA_OUTPUT_DIR						= "JavaOutputDir"
CFG_JAVA_PACKAGE 							= "Package"
CFG_JAVA_CONSTANTS_CLASS 				= "ConstantClass"

CFG_SQL_TABLE_OUTPUT_FILE				= "SQLTableOutputFile"
CFG_TSQL_TABLE_OUTPUT_FILE				= "TSQLTableOutputFile"
CFG_PLSQL_TABLE_OUTPUT_FILE				= "PLSQLTableOutputFile"
CFG_DB2SQL_TABLE_OUTPUT_FILE			= "DB2SQLTableOutputFile"
CFG_DB2400SQL_TABLE_OUTPUT_FILE			= "DB2400SQLTableOutputFile"

CFG_SQL_PROC_OUTPUT_FILE				= "SQLProcOutputFile"
CFG_TSQL_PROC_OUTPUT_FILE				= "TSQLProcOutputFile"
CFG_PLSQL_PROC_OUTPUT_FILE				= "PLSQLProcOutputFile"
CFG_DB2SQL_PROC_OUTPUT_FILE				= "DB2SQLProcOutputFile"
CFG_DB2400SQL_PROC_OUTPUT_FILE			= "DB2400SQLProcOutputFile"

#
# Groups used to identify the partition tables minor upgrade scripts.
#
GROUP_PARTITION_TABLE					= "<<GROUP>>_PARTITION_TABLE"
GROUP_PARTITION_PROCEDURE				= "<<GROUP>>_PARTITION_PROCEDURE"
GROUP_PARTITION_PROC					= "<<GROUP>>_PARTITION_PROC"

#
# Placeholder used to mark the partition number in scripts used by minor 
# upgrade.
#
PARTITION_PLACEHOLDER 					= "___PARTITION_NR__"

#
# Index constants into config[CFG_TABLES][tablename] list
#
IDX_SHORT_SYNONYM 						= 0
IDX_PARTITION_COLUMN						= 1
IDX_SQL_TEMPLATE_FILE 					= 2
IDX_EXPLODED_IDENTITY_COLUMN			= 3
IDX_EXPLODED_FACTOR						= 4

#==============================================================================#
# Generator Class																					 #
#==============================================================================#

class Generator:
	#
	# 'Public' DB Object names as required by the caller to make use of this 
	# framework.
	#
	JAVA_NAMES = \
	{
		"PROC_PREPARE_PENDING_PARTITION"	 : PROC_PREPARE_PENDING,
		"PROC_ACTIVATE_PENDING_PARTITION" : PROC_ACTIVATE_PENDING,
		"PROC_GET_CURRENT_PARTITION_INFO" : PROC_GET_CURRENT_PARTITION_INFO,
		"PROC_DROP_AGED_TABLES"				 : PROC_DROP_AGED_TABLES,
	}

	#===========================================================================#
	# Initializes the Generator instance.
	def __init__ (this, config):
		this.config = config
		this.primary_table_info = None
		this.template_tables = {}
		this.exploded_tables_map = {}
		this.standard_table_names = []
		this.exploded_table_names = []
		this.parsed_files = {}
		this.object_ids = {}
		this.current_id = this.config["InitialObjectId"]

	#===========================================================================#
	# Overridable Methods.																		 #
	#===========================================================================#
	
	#===========================================================================#
	# Implementations should return a map of Java constants (keys) to their
	# string values. Values may be strings or ints and will be rendered as an
	# appropriately typed and initialized Java constant.
	def getJavaNamesMap(this):
		map = Generator.JAVA_NAMES
		new_map = {}
		for key in Generator.JAVA_NAMES.keys():
			new_map[key] = this.getObjectName(Generator.JAVA_NAMES[key])
		return new_map

	#===========================================================================#
	# This method is invoked during the writing of the headers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# header of the partitioned table generic SQL output file.
	def getSQLHeader(this):
		return this.getHeader()

	#---------------------------------------------------------------------------#
	# This method is invoked during the writing of the headers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# header of the TSQL partitioned table output file.
	def getTSQLHeader(this):
		return this.getHeader()

	#---------------------------------------------------------------------------#
	# This method is invoked during the writing of the headers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# header of the PLSQL partitioned table output file.
	def getPLSQLHeader(this):
		return this.getHeader()

	#---------------------------------------------------------------------------#
	# This method is invoked during the writing of the headers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# header of the DB2SQL partitioned table output file.
	def getDB2SQLHeader(this):
		return this.getHeader()
		
	#---------------------------------------------------------------------------#
	# This method is invoked during the writing of the headers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# header of the DB2400SQL partitioned table output file.
	def getDB2400SQLHeader(this):
		return this.getHeader()

	#===========================================================================#
	# This method is invoked during the writing of the trailers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# trailer of the generic SQL partitioned table output file.
	def getSQLTrailer(this):
		return []

	#---------------------------------------------------------------------------#
	# This method is invoked during the writing of the trailers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# trailer of the TSQL partitioned table output file.
	def getTSQLTrailer(this):
		return []

	#---------------------------------------------------------------------------#
	# This method is invoked during the writing of the trailers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# trailer of the PLSQL partitioned table output file.
	def getPLSQLTrailer(this):
		return []

	#---------------------------------------------------------------------------#
	# This method is invoked during the writing of the trailers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# trailer of the DB2SQL partitioned table output file.
	def getDB2SQLTrailer(this):
		return []
		
	#---------------------------------------------------------------------------#
	# This method is invoked during the writing of the trailers.
	#
	# Subclasses should implement this method should they wish to add SQL to the 
	# trailer of the DB2400SQL partitioned table output file.
	def getDB2400SQLTrailer(this):
		return []

	#===========================================================================#
	def generateTSQLActivatePendingProcHook(this, stage):
		return []
	
	#---------------------------------------------------------------------------#
	def generatePLSQLActivatePendingProcHook(this, stage):
		return []

	#---------------------------------------------------------------------------#
	def generateDB2SQLActivatePendingProcHook(this, stage):
		return []

	#---------------------------------------------------------------------------#
	def generateDB2400SQLActivatePendingProcHook(this, stage):
		return []

	#===========================================================================#
	def generateTSQLCreatePartitionProcHook(this, stage):
		return []
		
	#---------------------------------------------------------------------------#
	def generatePLSQLCreatePartitionProcHook(this, stage):
		return []
	
	#---------------------------------------------------------------------------#
	def generateDB2SQLCreatePartitionProcHook(this, stage):
		return []
	
	#---------------------------------------------------------------------------#
	def generateDB2400SQLCreatePartitionProcHook(this, stage):
		return []

	#===========================================================================#
	def generateTSQLManualDropAllHook(this, stage):
		return []
		
	#---------------------------------------------------------------------------#
	def generatePLSQLManualDropAllHook(this, stage):
		return []
	
	#---------------------------------------------------------------------------#
	def generateDB2SQLManualDropAllHook(this, stage):
		return []
	
	#---------------------------------------------------------------------------#
	def generateDB2400SQLManualDropAllHook(this, stage):
		return []
		
	#===========================================================================#
	def generateTSQLDropPartitionProcHook(this, stage):
		return []
		
	#---------------------------------------------------------------------------#
	def generatePLSQLDropPartitionProcHook(this, stage):
		return []
	
	#---------------------------------------------------------------------------#
	def generateDB2SQLDropPartitionProcHook(this, stage):
		return []
	
	#---------------------------------------------------------------------------#
	def generateDB2400SQLDropPartitionProcHook(this, stage):
		return []

	#===========================================================================#
	# TSQL Hook for subclasses. Called for each table with an instance of
	# SQLServerObjects.Table. Return an array of strings which will be written 
	# out to the output file as part of the proc.
	def generateTSQLRefreshGlobalViewsProcHook(this, stage, table):
		return []

	#---------------------------------------------------------------------------#
	# DB2 Hook for subclasses as per the explanation above.
	def generateDB2SQLRefreshGlobalViewsProcHook(this, stage, table):
		return []
		
	#---------------------------------------------------------------------------#
	# DB2400 Hook for subclasses as per the explanation above.
	def generateDB2400SQLRefreshGlobalViewsProcHook(this, stage, table):
		return []

	#===========================================================================#
	# TSQL Hook for subclasses as per the explanation above (except
	# for PROC_CREATE_SPECIFIC_TABLE). There is only one stage (0 - after
	# the partition is created, but before the triggers are created).
	# The second list returned is a list of dependencies for this
	# hook.
	def generateTSQLCreateSpecificTableProcHook(this, stage, table):
		return ([], [])

	#---------------------------------------------------------------------------#
	# PLSQL Hook for subclasses as per the explanation above.
	def generatePLSQLCreateSpecificTableProcHook(this, stage, table):
		return ([], [])
		
	#---------------------------------------------------------------------------#
	# DB2 Hook for subclasses as per the explanation above.
	def generateDB2SQLCreateSpecificTableProcHook(this, stage, table):
		return ([], [])
		
	#---------------------------------------------------------------------------#
	# DB2400 Hook for subclasses as per the explanation above.
	def generateDB2400SQLCreateSpecificTableProcHook(this, stage, table):
		return ([], [])

	#===========================================================================#
	def getSQLAgedTableProcDefn(this, proc_name, drop_expired_proc_name):
		return None

	#===========================================================================#
	# Implementation Methods.																	 #
	#===========================================================================#

	#===========================================================================#
	def die(this, msg):
		sys.stderr.write(msg + "\n")
		sys.exit(1)

	#===========================================================================#
	# Ensures that the specified object name is valid for all supported database
	# platforms.
	#
	# Returns the object name as specified to allow this method to be invoked
	# inline.
	def validateObjectName(this, name):
		if (len(name) > 30):
			this.die("Object name '" + name + "' exceeds 30 chars. Consider a short synonym or shorten the group name.")
		
		return name

	#===========================================================================#
	# Ensures that the specified constraint name is valid for all supported 
	# database platforms.
	#
	# return the constraint name as specified to allow this method to be invoked
	# inline.
	def validateConstraintName(this, name):
		if (len(name) > 18):
			this.die("Constraint name '" + name + "' exceeds 18 chars.")
		
		return name
		
	#===========================================================================#
	# Validates the table configuration.
	def validateTables(this):
		for table_name in this.config[CFG_TABLES].keys():
		
			# Ensure that the specified table object exists.
			if (not this.template_tables.has_key(table_name)):
				this.die("No template table definition found for table '" + table_name + "'")

			# Ensure the partition column exists and is appropriate.
			table = this.template_tables[table_name]
			part_col_name = this.config[CFG_TABLES][table_name][IDX_PARTITION_COLUMN]
			column = table.getColumn(part_col_name)
			if (column is None):
				this.die("Partition column '" + part_col_name + "' doesn't exist on table '" + table_name + "'")
				
			# Flag exploded tables (tables which have multiple entries per entry
			# in the primary table.
			if (this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN] is not None):
				this.exploded_tables_map[table_name] = 1
				this.exploded_table_names.append(table_name)
			else:
				this.exploded_tables_map[table_name] = 0
				this.standard_table_names.append(table_name)
				
		# Set the primary table flag. Raise an exception if no primary table has
		# been specified.
		try:
			this.primary_table_info = this.config[CFG_PRIMARY_TABLE]
		except KeyError:
			this.die("No info for primary table '" + this.config[CFG_PRIMARY_TABLE] + "'")

	#===========================================================================#
	# Used to write out the specified lines to the specified filename.
	def writeFile(this, filename, lines, append=1):
		if (filename is None):
			TSQLParserTools.writeFile(filename, lines, append)
			return

		ext = string.upper(os.path.splitext(filename)[1])
		if (ext == ".JAVA"):
			outdir = this.config[CFG_JAVA_OUTPUT_DIR]
			pkg = this.config[CFG_JAVA_PACKAGE]
			if (pkg is not None):
				pkg = string.replace(pkg, ".", "\\")
				outdir = outdir + "\\" + pkg
		else:
			outdir = this.config[CFG_SQL_OUTPUT_DIR]
		
		if (not os.path.exists(outdir)):
			os.makedirs(outdir)
		
		TSQLParserTools.writeFile(outdir + "\\" + filename, lines, append)
		
	#===========================================================================#
	# Returns the default header for SQL output files.
	def getHeader(this):
		return \
			[
			"--",
			"-- Generated @ " + time.strftime("%H:%M:%S %d/%m/%Y", time.localtime(time.time())),
			"--",
			""
			]
		
	#===========================================================================#
	# Write the headers to each of the output files.
	def writeHeaders(this):
		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], this.getSQLHeader(), append=0)
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], this.getTSQLHeader(), append=0)
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], this.getPLSQLHeader(), append=0)
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], this.getDB2SQLHeader(), append=0)
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], this.getDB2400SQLHeader(), append=0)

	#===========================================================================#
	# Write the trailer to each of the output files.
	def writeTrailers(this):
		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], this.getSQLTrailer())
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], this.getTSQLTrailer())
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], this.getPLSQLTrailer())
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], this.getDB2SQLTrailer())
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], this.getDB2400SQLTrailer())

	#===========================================================================#
	# Retrieve the specified source file from the input directory.
	def getSourceFile(this, name):
		return os.path.join(this.config[CFG_INPUT_DIR], name)

	#===========================================================================#
	# Retrieve the short synonym for the specified table name. If no synonym was
	# specified for the table in the table configuration, the table name is 
	# returned as is.
	def getShortSynonym(this, table_name):
		syn = this.config[CFG_TABLES][table_name][IDX_SHORT_SYNONYM]
		
		if (syn is None):
			syn = table_name
		
		return syn

	#===========================================================================#
	# Returns the expanded object name for the specified object template. This
	# is done by replacing the <<GROUP>> and <<TABLE>> flags with the values
	# specified in the configuration.
	def getObjectName(this, name_template, table_name=None):
		name = name_template
		name = re.sub("<<GROUP>>", this.config[CFG_GROUP_NAME], name)
		
		if (table_name is not None):
			name = re.sub("<<TABLE>>", this.getShortSynonym(table_name), name)
			name = re.sub("<<TABLE>>", table_name, name)
		
		this.validateObjectName(name)
		
		return name

	#===========================================================================#
	# Retrieve the name of the table which stored the partition table 
	# information.
	def getPartitionInfoTableName(this):
		return this.getObjectName(this.config["PartitionInfoTable"])

	#===========================================================================#
	# Returns the table object associated with the specified table name.
	def getTable(this, table_name):
		return this.template_tables[string.lower(table_name)]

	#===========================================================================#
	# Locates any as yet unknown table objects for each of the defined template
	# tables and adds them to the template_tables map, simplifying lookup
	# later on.
	def getTemplateTables(this, parsed_tables):
		for table in parsed_tables:
			if (this.config[CFG_TABLES].has_key(string.lower(table.getName()))):
				this.template_tables[string.lower(table.getName())] = table

	#===========================================================================#
	# Retrieves the next object id, used by the SQL Parser.
	def getNextID(this):
		rid = this.current_id
		this.current_id = this.current_id + 1
		return rid
		
	#===========================================================================#
	# Returns the object header for the specified type, group and name.
	#
	# Object headers are used by the install framework during installation to
	# detect the start of a SQL object.
	def getObjectHeader(this, otype, ogroup, oname, dependencies=[]):
		if (this.object_ids.has_key(oname)):
			id = this.object_ids[oname]
		else:
			id = this.getNextID()
			this.object_ids[oname] = id
		
		return SQLServerObjects.BeginObject(oname, ogroup, otype, id, dependencies)

	#===========================================================================#
	# Returns the object trailer for the specified type and name.
	#
	# Object trailers are used by the install framework during installation to
	# detect the end of a SQL object.
	def getObjectTrailer(this, otype, oname):
		if (this.object_ids.has_key(oname)):
			id = this.object_ids[oname]
		else:
			raise "No ID defined for '" + oname + "' in getObjectTrailer()"
		
		return SQLServerObjects.EndObject(id)

	#===========================================================================#
	# Utility method which defers to the getObjectHeader method for a partition
	# procedure definition.
	def getProcedureHeader(this, proc_name, dependencies=[]):
		group_name = this.getObjectName(GROUP_PARTITION_PROC)
		return this.getObjectHeader("PROCEDURE", group_name.upper(), proc_name, dependencies)

	#===========================================================================#
	# Utility method which defers to the getObjectHeader method for a procedure
	# definition.
	def getNormalProcedureHeader(this, proc_name, dependencies=[]):
		return this.getObjectHeader("PROCEDURE", "PROCEDURE", proc_name, dependencies)	

	#===========================================================================#
	# Utility method which defers to the getObjectTrailer method for a procedure
	# definition. 
	def getProcedureTrailer(this, proc_name):
		return this.getObjectTrailer("PROCEDURE", proc_name)

	#===========================================================================#
	# Utility method which defers to the getObjectHeader method for a procedure
	# definition.
	def getPrivilegeHeader(this, oname, ptype, pgrantee):
		priv_obj_name = oname + "." + ptype + "." + pgrantee
		if (this.object_ids.has_key(priv_obj_name)):
			pid = this.object_ids[priv_obj_name]
		else:
			pid = this.getNextID()
			this.object_ids[priv_obj_name] = pid
		return SQLServerObjects.BeginPrivilege(ptype, pgrantee, pid)

	#===========================================================================#
	# Utility method which defers to the getObjectHeader method for a procedure
	# definition.
	def getPrivilegeTrailer(this, oname, ptype, pgrantee):
		priv_obj_name = oname + "." + ptype + "." + pgrantee
		if (this.object_ids.has_key(priv_obj_name)):
			pid = this.object_ids[priv_obj_name]
		else:
			raise "No ID defined for '" + priv_obj_name + "' in getPrivilegeTrailer()"
		return SQLServerObjects.EndPrivilege(pid)
	
	#===========================================================================#
	# Converts a list of strings into a TSQL multiline string.
	#
	# SQL Server has an 8K limitation on the length of stored procedure strings.
	# Concatenating these strings together on a line by line basis, allows a 
	# longer string to be specified for the EXEC statement.
	def convertToTSQLMultiLineString(this, input_lines):
		output_lines = []
		
		for input_line in TSQLParserTools.Coalesce(input_lines):
			output_lines.append("'" + input_line + " ' + ")
			
		return output_lines
		
	#===========================================================================#
	# Converts a list of strings into a DB2/LUW or DB2/400 multiline string.
	#
	# Long strings are not handled particularly well by the various JDBC drivers.
	# Concatenating a long dynamic string line by line, helps to resolve these
	# problems.
	def convertToDB2MultiLineString(this, input_lines):
		output_lines = []
		
		for input_line in TSQLParserTools.Coalesce(input_lines):
			output_lines.append("'" + input_line + " ' || ")
			
		return output_lines

	#===========================================================================#
	# This function retrieves the shortend name of the table (in the case that it 
	# might be too long when used in other places. It returns either the name 
	# without underscores, or the first and last 4 characters of the name without 
	# underscores.  
	#
	# NB: This combination should not be a substring of the table name, else the 
	# search and replace won't work correctly.
	def getShortenedName(this, name):
		name = name.replace('_', '')
		
		if len(name) <= 8:
			return name
		else:
			return name[:4] + name[len(name)-4:]
			
	#===========================================================================#
	def parameterizeTableName(this, input_lines, table_name, replacement):
		input_lines = this.multiLineFindAndReplace(input_lines, "\\b" + table_name + "\\b", replacement)
		input_lines = this.multiLineFindAndReplace(input_lines, "\\b" + table_name + "_", replacement + "_")
		input_lines = this.multiLineFindAndReplace(input_lines, "_" + table_name, "_" + replacement)
		return input_lines

	#===========================================================================#
	# This function replaces all occurrences of string in a list of lines with a 
	# different string. It does replace commented lines i.e. lines starting --.
	def multiLineFindAndReplace(this, input_lines, find_string, replace_string):
		output_lines = []
		
		for input_line in input_lines:
			index = string.find(input_line, "--")
			if (index < 0):
				output_lines.append(re.sub(find_string, replace_string, input_line))
			else:
				output_lines.append(re.sub(find_string, replace_string, input_line[0:index]) + input_line[index:])
			
		return output_lines		

	#===========================================================================#
	# Search for "CREATE TABLE", and then add ( v_tablespace_str || ) just 
	# before the first occurence of ";" 
	def appendTableSpace(this, input_lines):
		output_lines = []
		found_table = False

		for line in input_lines:
			if (line.find("CREATE TABLE") > 0):
				found_table = True
			if (found_table):
				if (line.find(";") > 0):
					line = "		'' ||	v_tablespace_str || " + line
					found_table = False
			output_lines.append(line)

		return output_lines
	
	#===========================================================================#
	# Generate a dynamic SQL string list give an object list definition.
	def generateDynamicSQLObjectDefinition(this, lang, defn):
		if (lang == "TSQL"):
			return this.generateDynamicTSQLObjectDefinition(defn)
		elif (lang == "PLSQL"):
			return this.generateDynamicPLSQLObjectDefinition(defn)
		elif (lang == "DB2SQL"):
			return this.generateDynamicDB2SQLObjectDefinition(defn)
		elif (lang == "DB2400SQL"):
			return this.generateDynamicDB2400SQLObjectDefinition(defn)
		raise "Unknown language: "+str(lang)
		
	#---------------------------------------------------------------------------#
	# Generate a dynamic TSQL string list give an object list definition.
	def generateDynamicTSQLObjectDefinition(this, defn):	
		return \
			[
				"	EXEC('' +",
				TSQLParserTools.TabOutLines(2, TSQLParserTools.Coalesce(this.convertToTSQLMultiLineString(defn))),
				"	'');",
				""
			]
					
	#---------------------------------------------------------------------------#
	# Generate a dynamic PLSQL string list give an object list definition.
	def generateDynamicPLSQLObjectDefinition(this, defn):
		return \
			[
				"	v_stmt := '",
				TSQLParserTools.TabOutLines(2, TSQLParserTools.Coalesce(defn)),
				"	';",
				"	EXECUTE IMMEDIATE v_stmt;",
				""
			]
	
	#---------------------------------------------------------------------------#
	# Generate a dynamic DB2SQL string list give an object list definition.
	def generateDynamicDB2SQLObjectDefinition(this, defn):
		return \
			[
				"	SET v_stmt = '' || ",
				TSQLParserTools.TabOutLines(2, TSQLParserTools.Coalesce(this.convertToDB2MultiLineString(defn))),
				"	'';",
				"	EXECUTE IMMEDIATE v_stmt;",
				""
			]
	
	#---------------------------------------------------------------------------#
	# Generate a dynamic DB2400SQL string list give an object list definition.
	def generateDynamicDB2400SQLObjectDefinition(this, defn):
		return \
			[
				"	SET v_stmt = '' || ",
				TSQLParserTools.TabOutLines(2, TSQLParserTools.Coalesce(this.convertToDB2MultiLineString(defn))),
				"	'';",
				"	EXECUTE IMMEDIATE v_stmt;",
				""
			]
		
	#---------------------------------------------------------------------------#
	# Removed the markup added by the TSQLParser and returns the raw SQL 
	# statements.
	def removeObjectMarkup(this, sql):
		
		new_sql = []
		
		REGEXP_BEGIN = re.compile('--\[BEGIN ')
		
		REG_EXP_END = re.compile('--\[END ')
		
		for line in sql:
			
			match = REGEXP_BEGIN.search(line)
			
			if (match is not None):
				continue
			
			match = REG_EXP_END.search(line)
			
			if (match is not None):
				continue
				
			if (len(line.strip()) == 0):
				continue
				
			new_sql += [line]
			
		return new_sql
		
	#===========================================================================#
	def convertSQLToDynamicSQL(this, table_name, lang, partition_clause, sql, new_sql):
		identity_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
		
		REGEXP_BEGIN_OBJECT = re.compile('--\[BEGIN OBJECT: NAME\((\S+?)\) GROUP\((\S+?)\) TYPE\((\S+?)\) ID\((\d+)\)\]--')
		# group 1 = object name
		# group 2 = object group
		# group 3 = object type
		# group 4 = object id

		REGEXP_BEGIN_ATTRIB = re.compile('--\[BEGIN ATTRIBUTE: (\S+?)\((\S+?)\) ID\((\d+)\)\]--')
		# group 1 = attrib type
		# group 2 = attrib name
		# group 3 = attrib id

		REGEXP_BEGIN_PRIVILEGE = re.compile('--\[BEGIN PRIVILEGE: TYPE\((\S+?)\) GRANTEE\((\S+?)\) ID\((\d+)\)\]--')
		# group 1 = privilege type
		# group 2 = privilege grantee
		# group 3 = privilege id

		REGEXP_END_OBJECT = re.compile('--\[END OBJECT: ID\((\d+)\)\]--')
		REGEXP_END_ATTRIB = re.compile('--\[END ATTRIBUTE: ID\((\d+)\)\]--')
		REGEXP_END_PRIVILEGE = re.compile('--\[END PRIVILEGE: ID\((\d+)\)\]--')
		# group 1 = object id
		
		object_defn = []
		out_of_line_attrib_defns = []
		out_of_line_privilege_defns = []
		cur_out_of_line_attrib_defn = []
		cur_out_of_line_privilege_defn = []
		
		dyn_sql = []

		opened_first = 0
		waiting_for_begin_object = True
		waiting_for_end_attrib = False
		waiting_for_end_privilege = False
		collect_object_defn = True
		collect_curr_attrib = False
		current_object_type = None
		
		for line in sql:		
			if (waiting_for_end_attrib):
				match = REGEXP_END_ATTRIB.search(line)
				if (match is not None):
					# We've found it, we're done
					if (len(cur_out_of_line_attrib_defn) > 0):
						# We have an attribute definition we want to keep, store it
						out_of_line_attrib_defns.append(cur_out_of_line_attrib_defn)
						cur_out_of_line_attrib_defn = []
					waiting_for_end_attrib = False
					continue		# Skip the END ATTRIBUTE tag
				else:
					if (collect_curr_attrib):
						cur_out_of_line_attrib_defn.append(line)
						
			if (waiting_for_end_privilege):
				match = REGEXP_END_PRIVILEGE.search(line)
				if (match is not None):
					# The end privilege line has been found.
					if (len(cur_out_of_line_privilege_defn) > 0):
						# Store the collected privilege defintion.
						out_of_line_privilege_defns.append(cur_out_of_line_privilege_defn)
						cur_out_of_line_privilege_defn = []
					waiting_for_end_privilege = False
					continue
				else:
					cur_out_of_line_privilege_defn.append(line)
		
			if (waiting_for_begin_object):
				match = REGEXP_BEGIN_OBJECT.search(line)
				if (match is not None):
					waiting_for_begin_object = False
					collect_object_defn = True
					current_object_type = string.upper(match.group(2))
					continue		# Skip the BEGIN OBJECT tag
				else:
					# We're still looking for the start of an object
					continue
		
			if (line.strip() == ""):
				# Skip empty lines
				continue
				
			# Chop off trailing whitespace on the line (this includes the newline character)
			line = string.rstrip(line)
				
			# Now, we either find an attribute or the end of the object.
			# Either way, we're done with the CREATE TABLE
			match = REGEXP_END_OBJECT.search(line)
			if (match is not None):
				# End of the object, we're all done here.
				waiting_for_begin_object = True

				# Oracle dynamic table definitions must be created as true 
				# partitioned tables.
				if ((lang == "PLSQL") and (partition_clause is not None) and (current_object_type == "TABLE")):
					object_defn.append(partition_clause)

				dyn_sql.append(this.generateDynamicSQLObjectDefinition(lang, object_defn))
				object_defn = []
				
				continue

			# The object has not come to an end (i.e. no end tag as yet). If the
			# current line is an attribute or privilege then we are done with the
			# object and can collect the attrib or privilege details.
			
			match = REGEXP_BEGIN_ATTRIB.search(line)
			if (match is not None):
				# Start of an attribute, we're done with the object definition
				collect_object_defn = False
				attrib_type = match.group(1)
				if (attrib_type == "INDEX"):		# We want this one, STATISTICS potentially too
					collect_curr_attrib = True
				elif (attrib_type == "PRIMARY_KEY"):
					collect_curr_attrib = True
				else:
					collect_curr_attrib = False
				waiting_for_end_attrib = True
				continue		# Skip the BEGIN ATTRIBUTE tag
				
			match = REGEXP_BEGIN_PRIVILEGE.search(line)
			if (match is not None):
				# We are interested in all types of privileges so simply set the
				# waiting for end privilege flag.
				waiting_for_end_privilege = True
				continue
			
			# Need to dynamically seed identity column definitions.
			if (lang == "TSQL"):
				if (identity_col is not None):
					if (re.search(identity_col + ".*IDENTITY", line) is not None):
						line = re.sub("IDENTITY\((\d+),(\d+)\)", "IDENTITY(' + @identity_seed + ',\g<2>)", line)
			elif (lang == "PLSQL"):
				if (identity_col is not None):
					seq_name = SQLServerObjects.GetIdentitySequenceName(table_name)
					if (re.search("CREATE SEQUENCE.*" + seq_name, line) is not None):
						line = re.sub("START WITH (\d+)", "START WITH ' || v_identity_seed || '", line)
			elif (lang == "DB2SQL"):	
				if (identity_col is not None):
					if (re.search(identity_col + ".*IDENTITY", line) is not None):
						line = re.sub("START WITH (\d+)", "START WITH '|| CAST(RTRIM(CHAR(v_identity_seed)) AS VARCHAR(20)) ||'", line)
			elif (lang == "DB2400SQL"):	
				if (identity_col is not None):
					if (re.search(identity_col + ".*IDENTITY", line) is not None):
						line = re.sub("START WITH (\d+)", "START WITH '|| CAST(RTRIM(CHAR(v_identity_seed)) AS VARCHAR(20)) ||'", line)

			# This is still part of the table definition, if we're still collecting 
			# it.
			if (collect_object_defn):
				object_defn.append(line)
				
		for attrib_defn in out_of_line_attrib_defns:
			dyn_sql.append(this.generateDynamicSQLObjectDefinition(lang, attrib_defn))
		
		for privilege_defn in out_of_line_privilege_defns:
			dyn_sql.append(this.generateDynamicSQLObjectDefinition(lang, privilege_defn))
				
		return TSQLParserTools.Coalesce((new_sql, dyn_sql))
		
	#===========================================================================#
	# Returns the partition table clause used by the PLSQL implementation.
	def getPLSQLTablePartitionClause(this, table_name, partition_column, dynamic=True):
		if (dynamic):
			size_defn = "' || (v_partition_size + 1) || '"
		else:
			size_defn = str(this.config[CFG_DEFAULT_PART_SIZE])
		clause = \
			[
			"PARTITION BY RANGE (" + partition_column + ")",
			"(",
			"	PARTITION " + string.upper(table_name) + "_1 VALUES LESS THAN (" + size_defn + ")",
			")"
			]
		return clause

	#===========================================================================#
	# Generation Methods																			 #
	#===========================================================================#
	
	#===========================================================================#
	# For a new installation the above template tables and their respective views 
	# won't yet exist. This causes a warning on Oracle and a fatal error on DB2 
	# because we're creating procs that reference non-existent objects. To avoid 
	# this, we take special measures here. For DB2 we create dummy tables using 
	# the above templates, and initial views. Table and view creation happen 
	# before proc creation during the install, so these guys will exist by the 
	# time the procs are created. For Oracle, we create the first table and 
	# partition up front.
	def generateDummyTemplateTablesAndViews(this):
		for table_name in this.config[CFG_TABLES].keys():
			table = this.template_tables[table_name]

			#---------------------------------------------------------------------#
			# Oracle: Create tables with first partition and appropriate          #
			#         synonyms.																	 #
			#---------------------------------------------------------------------#
			
			table.setTargetUpgradeFramework(True)
			table_plsql = string.split(table.toPLSQLString(), "\n")
			table.setTargetUpgradeFramework(False)

			# Partition clause.
			partition_column = this.config[CFG_TABLES][table_name][IDX_PARTITION_COLUMN]
			partition_clause_plsql = this.getPLSQLTablePartitionClause(table.getName(), partition_column, False)
			
			# Replace the first lone ')' flush against the left and insert the 
			# partitioning clause just after it. This relies on the parser 
			# outputting table definitions with no lone closing round braces. This 
			# is fairly safe.
			plsql = [""]
			for line in table_plsql:
				plsql.append(line)
				if (line.rstrip() == ")"):
					plsql.append(partition_clause_plsql)
					
			# We need to add an entry to the partitioned meta data table too.
			plsql.append( \
				[
					"",
					this.getObjectHeader("DATA", "DATA_INSTALL", "initial_partition"),
					"INSERT INTO " + this.getPartitionInfoTableName() + "(",
					"	partition_nr,",
					"	min_row_nr,",
					"	max_row_nr,",
					"	refresh_row_nr,",
					"	creation_date,",
					"	start_date,",
					"	end_date,",
					"	state)",
					"VALUES(",
					"	1,",
					"	0,",
					"	" + str(this.config[CFG_DEFAULT_PART_SIZE]-1) + ",",
					"	" + str(this.config[CFG_DEFAULT_PART_SIZE]-1 + 10000) + ",",
					"	SYSTIMESTAMP,",
					"	SYSTIMESTAMP,",
					"	NULL,",
					"	1)",
					this.getObjectTrailer("PROCEDURE", "initial_partition")
				])
				
			#
			# To simplify our lives we create _CURRENT synonyms on Oracle
			# so we can reference tables via their name or their 'current'
			# view.
			#
			table_name = string.upper(table.getName())
			current_synonym = table_name + "_CURRENT"
			plsql.append( \
				[
					"",
					this.getObjectHeader("SYNONYM", "SYNONYM", current_synonym),
					"CREATE SYNONYM " + current_synonym + " FOR " + table_name,
					this.getObjectTrailer("SYNONYM", "initial_partition")
				])

			this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], plsql)
	
			#---------------------------------------------------------------------#
			# DB2/LUW: Create dummy tables and initial views.							 #
			#---------------------------------------------------------------------#
			
			orig_name = table.getName()
			new_name = orig_name + "_1"
			this.validateObjectName(new_name)

			# Table defn using dummy name.
			table.setName(new_name)
			table.setTargetUpgradeFramework(True)
			table_db2sql = string.split(table.toDB2String(), "\n")
			table.setTargetUpgradeFramework(False)
			table.setName(orig_name)

			# Views. These are named <table> and <table>_current.
			global_view = table.getName()
			current_view = table.getName() + "_current"
			this.validateObjectName(global_view)
			this.validateObjectName(current_view)
			view_defn = \
				[
					this.getObjectHeader("VIEW", "VIEW", global_view),
					"CREATE VIEW " + global_view + " AS SELECT * FROM " + new_name,
					this.getObjectTrailer("VIEW", global_view),
					"",
					this.getObjectHeader("VIEW", "VIEW", current_view),
					"CREATE VIEW " + current_view + " AS SELECT * FROM " + new_name,
					this.getObjectTrailer("VIEW", current_view)
				]
				
			db2sql = \
				[
					"",
					table_db2sql,
					"",
					view_defn
				]

			# We need to add an entry to the partitioned meta data table too
			db2sql.append( \
				[
					"",
					this.getObjectHeader("DATA", "DATA_INSTALL", "initial_partition"),
					"INSERT INTO " + this.getPartitionInfoTableName() + "(",
					"	partition_nr,",
					"	min_row_nr,",
					"	max_row_nr,",
					"	refresh_row_nr,",
					"	creation_date,",
					"	start_date,",
					"	end_date,",
					"	state)",
					"VALUES(",
					"	1,",
					"	0,",
					"	" + str(this.config[CFG_DEFAULT_PART_SIZE]-1) + ",",
					"	" + str(this.config[CFG_DEFAULT_PART_SIZE]-1 + 10000) + ",",
					"	CURRENT TIMESTAMP,",
					"	CURRENT TIMESTAMP,",
					"	NULL,",
					"	1)",
					this.getObjectTrailer("PROCEDURE", "initial_partition")
				])

			this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], db2sql)
			
			#---------------------------------------------------------------------#
			# SQL Server: Create dummy tables and initial views.						 #
			#---------------------------------------------------------------------#
			
			orig_name = table.getName()
			new_name = orig_name + "_1"
			this.validateObjectName(new_name)

			# Table defn using dummy name.
			table.setName(new_name)
			table.setTargetUpgradeFramework(True)
			table_tsql = string.split(table.toTSQLString(), "\n")
			table.setTargetUpgradeFramework(False)
			table.setName(orig_name)

			# Views. These are named <table> and <table>_current.
			global_view = table.getName()
			current_view = table.getName() + "_current"
			this.validateObjectName(global_view)
			this.validateObjectName(current_view)
			view_defn = \
				[
					this.getObjectHeader("VIEW", "VIEW", global_view),
					"CREATE VIEW " + global_view + " AS SELECT * FROM " + new_name,
					this.getObjectTrailer("VIEW", global_view),
					"",
					this.getObjectHeader("VIEW", "VIEW", current_view),
					"CREATE VIEW " + current_view + " AS SELECT * FROM " + new_name,
					this.getObjectTrailer("VIEW", current_view)
				]
				
			tsql = \
				[
					"",
					table_tsql,
					"",
					view_defn
				]

			# We need to add an entry to the partitioned meta data table too
			tsql.append( \
				[
					"",
					this.getObjectHeader("DATA", "DATA_INSTALL", "initial_partition"),
					"INSERT INTO " + this.getPartitionInfoTableName() + "(",
					"	partition_nr,",
					"	min_row_nr,",
					"	max_row_nr,",
					"	refresh_row_nr,",
					"	creation_date,",
					"	start_date,",
					"	end_date,",
					"	state)",
					"VALUES(",
					"	1,",
					"	0,",
					"	" + str(this.config[CFG_DEFAULT_PART_SIZE]-1) + ",",
					"	" + str(this.config[CFG_DEFAULT_PART_SIZE]-1 + 10000) + ",",
					"	GETDATE(),",
					"	GETDATE(),",
					"	NULL,",
					"	1)",
					this.getObjectTrailer("PROCEDURE", "initial_partition")
				])

			this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], tsql)
			
			#---------------------------------------------------------------------#
			# DB2/400: Create dummy tables and initial views.							 #
			#---------------------------------------------------------------------#
			orig_name = table.getName()
			new_name = orig_name + "_1"
			this.validateObjectName(new_name)

			# Table defn using dummy name.
			table.setName(new_name)
			table.setTargetUpgradeFramework(True)
			table_db2400sql = string.split(table.toDB2400String(), "\n")
			table.setTargetUpgradeFramework(False)
			table.setName(orig_name)

			# Views. These are named <table> and <table>_current.
			global_view = table.getName()
			current_view = table.getName() + "_current"
			this.validateObjectName(global_view)
			this.validateObjectName(current_view)
			view_defn = \
				[
					this.getObjectHeader("VIEW", "VIEW", global_view),
					"CREATE VIEW " + global_view + " AS SELECT * FROM " + new_name,
					this.getObjectTrailer("VIEW", global_view),
					"",
					this.getObjectHeader("VIEW", "VIEW", current_view),
					"CREATE VIEW " + current_view + " AS SELECT * FROM " + new_name,
					this.getObjectTrailer("VIEW", current_view)
				]
				
			db2400sql = \
				[
					"",
					table_db2400sql,
					"",
					view_defn
				]
					
			# We need to add an entry to the partitioned meta data table too
			db2400sql.append( \
				[
					"",
					this.getObjectHeader("DATA", "DATA_INSTALL", "initial_partition"),
					"INSERT INTO " + this.getPartitionInfoTableName() + "(",
					"	partition_nr,",
					"	min_row_nr,",
					"	max_row_nr,",
					"	refresh_row_nr,",
					"	creation_date,",
					"	start_date,",
					"	end_date,",
					"	state)",
					"VALUES(",
					"	1,",
					"	0,",
					"	" + str(this.config[CFG_DEFAULT_PART_SIZE]-1) + ",",
					"	" + str(this.config[CFG_DEFAULT_PART_SIZE]-1 + 10000) + ",",
					"	CURRENT TIMESTAMP,",
					"	CURRENT TIMESTAMP,",
					"	NULL,",
					"	1)",
					this.getObjectTrailer("PROCEDURE", "initial_partition")
				])

			this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], db2400sql)
	
	#===========================================================================#
	# Generate the SQL to create the partition table for each of the database
	# platforms.
	def generatePartitionInfoTables(this):

		# Parse the input table script.
		source_sql_file = this.getSourceFile(this.config["PartitionInfoTableSource"])
		parser = TSQLParser.TSQLParser()
		parser.setTargetUpgradeFramework(True)
		parser.setInitialObjectID(this.getNextID())
		object_map = parser.parseSQLFile(source_sql_file)
		
		# Try to find the definition for the named partition info table.
		part_info_table = None
		for table in object_map[TSQLParser.TSQLParser.OBJ_TABLES]:
			if (table.getName() == this.getPartitionInfoTableName()):
				part_info_table = table
				break
		
		# Ensure that it exists.
		#
		if (part_info_table is None):
			raise "Couldn't locate table definition for '" + this.getPartitionInfoTableName() + "' in " + source_sql_file
			
		# Retrieve the CREATE TABLE statement and write it to each of the output
		# SQL files.
		this.writeFile(this.config[CFG_TSQL_TABLE_OUTPUT_FILE], (string.split(table.toTSQLString(), "\n"), ""))
		this.writeFile(this.config[CFG_PLSQL_TABLE_OUTPUT_FILE], (string.split(table.toPLSQLString(), "\n"),""))
		this.writeFile(this.config[CFG_DB2SQL_TABLE_OUTPUT_FILE], (string.split(table.toDB2String(), "\n"),""))
		this.writeFile(this.config[CFG_DB2400SQL_TABLE_OUTPUT_FILE], (string.split(table.toDB2400String(), "\n"),""))

		tsql_file = this.config[CFG_SQL_OUTPUT_DIR] + "\\" + this.config[CFG_TSQL_TABLE_OUTPUT_FILE]
		plsql_file = this.config[CFG_SQL_OUTPUT_DIR] + "\\" + this.config[CFG_PLSQL_TABLE_OUTPUT_FILE]
		db2sql_file = this.config[CFG_SQL_OUTPUT_DIR] + "\\" + this.config[CFG_DB2SQL_TABLE_OUTPUT_FILE]
		db2400sql_file = this.config[CFG_SQL_OUTPUT_DIR] + "\\" + this.config[CFG_DB2400SQL_TABLE_OUTPUT_FILE]

		group_name = this.config["GroupName"]
		
		re_begin_object = re.compile("<<GROUP>>_PARTITION_TABLE")		
		table_group = re.sub("<<GROUP>>", group_name, GROUP_PARTITION_TABLE)
		
		TSQLParserTools.renameFileObjectTags(tsql_file, table_group.upper())
		TSQLParserTools.renameFileObjectTags(plsql_file, table_group.upper())
		TSQLParserTools.renameFileObjectTags(db2sql_file, table_group.upper())
		TSQLParserTools.renameFileObjectTags(db2400sql_file, table_group.upper())
			
	#===========================================================================#
	# Generates the stored procedures to get the active partition info (including 
	# the active partition number).
	def generateGetPartitionInfoProcs(this):
		this.generateSQLGetCurrentPartitionInfoProc()
		this.generateSQLGetCurrentPartitionProc()
		this.generateSQLGetPartitionByRowProc()
		this.generateSQLGetPendingPartitionProc()
		
	#===========================================================================#
	# Generates the <<GROUP>>_get_partition_info for each of the supported
	# database platforms.
	def generateSQLGetCurrentPartitionInfoProc(this):
		this.generateTSQLGetCurrentPartitionInfoProc()
		this.generatePLSQLGetCurrentPartitionInfoProc()
		this.generateDB2SQLGetCurrentPartitionInfoProc()
		this.generateDB2400SQLGetCurrentPartitionInfoProc()
				
	#===========================================================================#
	# Generated the TSQL <<GROUP>>_get_partition_info stored procedure.
	def generateTSQLGetCurrentPartitionInfoProc(this):
		proc_name = this.getObjectName(PROC_GET_CURRENT_PARTITION_INFO)
		
		info_table_name = this.getPartitionInfoTableName()
		
		primary_table = this.config[CFG_PRIMARY_TABLE]
		primary_col = this.config[CFG_TABLES][primary_table][IDX_PARTITION_COLUMN]
		
		exploded_table_names = []
		for table_name in this.config[CFG_TABLES].keys():
			if (this.exploded_tables_map[table_name] == 1):
				exploded_table_names.append(table_name)

		body = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	DECLARE @current_partition_nr INTEGER",
				"	DECLARE @stmt NVARCHAR(4000)",
    			"	DECLARE @stmt_params NVARCHAR(4000)",
				"	DECLARE @primary_table_next_row_nr BIGINT",
			]
				
		for table_name in exploded_table_names:
			body.append("	DECLARE @" + table_name + "_next_row_nr BIGINT")

		body += \
			[	
				"	DECLARE @max_partition_nr INTEGER",
				"",
				"	EXEC tm_tv_get_current_partition @current_partition_nr OUTPUT",
				"",
				"	SET @stmt = 'SELECT @primary_table_next_row_nr = MAX(" + primary_col + ") FROM " + primary_table + "_' + CONVERT(VARCHAR(10), @current_partition_nr)",
				"	SET @stmt_params = '@primary_table_next_row_nr BIGINT OUTPUT'",
				"	EXEC sp_executesql",
				"		@stmt,",
				"		@stmt_params,",
				"		@primary_table_next_row_nr = @primary_table_next_row_nr OUTPUT",
				"",
			]
			
		for table_name in exploded_table_names:
			exploded_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body += \
				[
					"	SET @stmt = 'SELECT @" + table_name + "_next_row_nr = MAX(" + exploded_col + ") FROM " + table_name + "_' + CONVERT(VARCHAR(10), @current_partition_nr)",
					"	SET @stmt_params = '@" + table_name + "_next_row_nr BIGINT OUTPUT'",
					"	EXEC sp_executesql",
					"		@stmt,",
					"		@stmt_params,",
					"		@" + table_name + "_next_row_nr = @" + table_name + "_next_row_nr OUTPUT",
					"",
				]
		
		body += \
			[
				"	SELECT @max_partition_nr = MAX(partition_nr) FROM " + info_table_name + " WHERE state = 1"
				"",
				"	IF (@primary_table_next_row_nr IS NULL)",
				"	BEGIN",
				"		--",
				"		-- No rows are present in the primary table. Locate the minimum ",
				"		-- allowed row_nr is for the current table.",
				"		--",
				"		SELECT",
				"			@primary_table_next_row_nr = min_row_nr",
				"		FROM",
				"			" + info_table_name,
				"		WHERE",
				"			partition_nr = @max_partition_nr",
				"	END",
				"	ELSE",
				"	BEGIN",
				"		SELECT @primary_table_next_row_nr = @primary_table_next_row_nr + 1",
				"	END",
			]
			
		for table_name in exploded_table_names:
			exploded_factor = this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR]
			body += \
				[
					"	IF (@" + table_name + "_next_row_nr IS NULL)",
					"	BEGIN",
					"		--",
					"		-- No rows are present in the table. Calculate the minimum",
					"		-- row number by multiplying the primary table next row",
					"		-- number by the exploded factor.",
					"		--",
					"		SELECT @" + table_name + "_next_row_nr = @primary_table_next_row_nr * " + str(exploded_factor),
					"	END",
					"	ELSE",
					"	BEGIN",
					"		SELECT @" + table_name + "_next_row_nr = @" + table_name + "_next_row_nr + 1",
					"	END",
				]
			
		body += \
			[
				"",
				"	DECLARE @pending_partition_nr INT",
				"",
				"	SELECT ",
				"		@pending_partition_nr = COALESCE(MIN(partition_nr), -1)",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		state = 0",
				"",
				"	SELECT",
				"		@primary_table_next_row_nr AS primary_table_next_row_nr,",
			]
			
		for table_name in exploded_table_names:
			body.append("		@" + table_name + "_next_row_nr AS " + table_name + "_next_row_nr,")

		body += \
			[
				"		min_row_nr,",
				"		max_row_nr,",
				"		refresh_row_nr,",
				"		@pending_partition_nr",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		partition_nr = @max_partition_nr",
				"END",
				this.getProcedureTrailer(proc_name),
				"",
			]
	
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
	#===========================================================================#
	# Generated the PLSQL <<GROUP>>_get_partition_info stored procedure.
	def generatePLSQLGetCurrentPartitionInfoProc(this):
		proc_name = this.getObjectName(PROC_GET_CURRENT_PARTITION_INFO)
		
		info_table_name = this.getPartitionInfoTableName()
		
		primary_table = this.config[CFG_PRIMARY_TABLE]
		primary_view =  primary_table + "_current"		
		primary_col = this.config[CFG_TABLES][primary_table][IDX_PARTITION_COLUMN]
		
		exploded_table_names = []
		for table_name in this.config[CFG_TABLES].keys():
			if (this.exploded_tables_map[table_name] == 1):
				exploded_table_names.append(table_name)

		body = \
			[	
				this.getProcedureHeader(proc_name),
				"CREATE OR REPLACE PROCEDURE " + proc_name + "(",
				"	resultset1                      IN OUT  mosaic_types.refcur)",
				"IS",
				"	v_primary_table_next_row_nr    NUMBER(19, 0);",
			]
			
		for table_name in exploded_table_names:
			body.append("	v_" + table_name + "_next_row_nr NUMBER(19, 0);")
	
		body += \
			[
				"	v_max_partition_nr             NUMBER(10, 0);",
				"	v_pending_partition_nr         NUMBER(10, 0);",
				"BEGIN",
			]
				
		body += \
			[	
				"	BEGIN",
				"		SELECT",
				"			MAX(" + primary_col + ")",
				"		INTO",
				"			v_primary_table_next_row_nr",
				"		FROM",
				"			" + primary_view + ";",
				"	EXCEPTION",
				"		WHEN NO_DATA_FOUND THEN NULL;",
				"	END;",
				"",
			]
			
		for table_name in exploded_table_names:
			exploded_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body += \
				[
					"	BEGIN",
					"		SELECT",
					"			MAX(" + exploded_col + ")",
					"		INTO",
					"			v_primary_table_next_row_nr",
					"		FROM",
					"			" + table_name + "_current;",
					"	EXCEPTION",
					"		WHEN NO_DATA_FOUND THEN NULL;",
					"	END;",
					"",
				]
		
		body += \
			[
				"	BEGIN",
				"		SELECT",
				"			MAX(partition_nr)",
				"		INTO",
				"			v_max_partition_nr",
				"		FROM",
				"			" + info_table_name,
				"		WHERE",
				"			(state = 1);",
				"	EXCEPTION",
				"		WHEN NO_DATA_FOUND THEN NULL;",
				"	END;",
				"",
				"	IF (v_primary_table_next_row_nr IS NULL) THEN",
				"		--",
				"		-- No rows are present in the primary table. Locate the minimum",
				"		-- allowed row_nr is for the current table.",
				"		--",
				"		BEGIN",
				"			SELECT",
				"				min_row_nr",
				"			INTO",
				"				v_primary_table_next_row_nr",
				"			FROM",
				"				" + info_table_name,
				"			WHERE",
				"				(partition_nr = v_max_partition_nr);",
				"		EXCEPTION",
				"			WHEN NO_DATA_FOUND THEN NULL;",
				"		END;",
				"	ELSE",
				"		v_primary_table_next_row_nr := (v_primary_table_next_row_nr + 1);",
				"	END IF;",
				"",
			]
			
		for table_name in exploded_table_names:
			exploded_factor = this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR]
			body += \
				[
					"	IF (v_" + table_name + "_next_row_nr IS NULL) THEN",
					"		--",
					"		-- No rows are present in the table. Calculate the minimum",
					"		-- row number by multiplying the primary table next row",
					"		-- number by the exploded factor.",
					"		--",
					"		v_" + table_name + "_next_row_nr := (v_primary_table_next_row_nr * " + str(exploded_factor) + ");"
					"	ELSE",
					"		v_" + table_name + "_next_row_nr := (v_" + table_name + "_next_row_nr + 1);",
					"	END IF;",
					"",
				]
			
		body += \
			[
				"	BEGIN",
				"		SELECT",
				"			NVL(MIN(partition_nr), -1)",
				"		INTO",
				"			v_pending_partition_nr",
				"		FROM",
				"			" + info_table_name,
				"		WHERE",
				"			(state = 0);",
				"	EXCEPTION",
				"		WHEN NO_DATA_FOUND THEN NULL;",
				"	END;",
				"",
				"	OPEN resultset1 FOR SELECT",
				"		v_primary_table_next_row_nr AS primary_table_next_row_nr,",
			]
			
		for table_name in exploded_table_names:
			body.append("		v_" + table_name + "_next_row_nr AS " + table_name + "_next_row_nr,")
			
		body += \
			[
				"		min_row_nr,",
				"		max_row_nr,",
				"		refresh_row_nr,",
				"		v_pending_partition_nr",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		(partition_nr = v_max_partition_nr);",
				"END;",
				this.getProcedureTrailer(proc_name),
				"",
			]
	
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)
		
	#===========================================================================#
	# Generated the DB2SQL <<GROUP>>_get_partition_info stored procedure.
	def generateDB2SQLGetCurrentPartitionInfoProc(this):
		proc_name = this.getObjectName(PROC_GET_CURRENT_PARTITION_INFO)
		
		info_table_name = this.getPartitionInfoTableName()
		
		primary_table = this.config[CFG_PRIMARY_TABLE]
		primary_col = this.config[CFG_TABLES][primary_table][IDX_PARTITION_COLUMN]
		
		exploded_table_names = []
		for table_name in this.config[CFG_TABLES].keys():
			if (this.exploded_tables_map[table_name] == 1):
				exploded_table_names.append(table_name)

		body = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"DYNAMIC RESULT SETS 1",
				"CALLED ON NULL INPUT",
				"BEGIN",
				"	DECLARE v_current_partition_nr         INTEGER;",
				"	DECLARE v_stmt                         VARCHAR(32672);",
				"	DECLARE v_primary_table_next_row_nr    BIGINT;",
			]
				
		for table_name in exploded_table_names:
			body.append("	DECLARE v_" + table_name + "_next_row_nr BIGINT;")

		body += \
			[	
				"	DECLARE v_max_partition_nr             INTEGER;",
				"	DECLARE v_pending_partition_nr         INTEGER;",
				"	DECLARE resultset1 CURSOR WITH RETURN TO CLIENT FOR",
				"	SELECT",
				"		v_primary_table_next_row_nr AS primary_table_next_row_nr,",
			]
					
		for table_name in exploded_table_names:
			body.append("		v_" + table_name + "_next_row_nr AS " + table_name + "_next_row_nr,")

		body += \
			[
				"		min_row_nr,",
				"		max_row_nr,",
				"		refresh_row_nr,",
				"		v_pending_partition_nr",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		(partition_nr = v_max_partition_nr);",
				"",
				"	DECLARE cursor_next_row_nr CURSOR FOR",
				"		v_prepared_stmt;",
				"",
				"	CALL tm_tv_get_current_partition(v_current_partition_nr);",
				"",
				"	SET v_stmt = 'SELECT MAX(" + primary_col + ") FROM " + primary_table + "_'||CHAR(v_current_partition_nr);",
				"	PREPARE v_prepared_stmt FROM v_stmt;",
				"	OPEN cursor_next_row_nr;",
				"	FETCH cursor_next_row_nr INTO v_primary_table_next_row_nr;",
				"	CLOSE cursor_next_row_nr;", 
				"",
			]
			
		for table_name in exploded_table_names:
			exploded_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body += \
				[
					"	SET v_stmt = 'SELECT MAX(" + exploded_col + ") FROM " + table_name + "_'||CHAR(v_current_partition_nr);",
					"	PREPARE v_prepared_stmt FROM v_stmt;",
					"	OPEN cursor_next_row_nr;",
					"	FETCH cursor_next_row_nr INTO v_" + table_name + "_next_row_nr;",
					"	CLOSE cursor_next_row_nr;", 
					"",
				]
		
		body += \
			[
				"	SELECT MAX(partition_nr) INTO	v_max_partition_nr FROM	" + info_table_name + " WHERE (state = 1);",
				"",
				"	IF (v_primary_table_next_row_nr IS NULL) THEN",
				"		--",
				"		-- No rows are present in the primary table. Locate the minimum",
				"		-- allowed row_nr is for the current table.",
				"		--",
				"		SELECT min_row_nr	INTO v_primary_table_next_row_nr FROM " + info_table_name + " WHERE (partition_nr = v_max_partition_nr);",	
				"	ELSE",
				"		SET v_primary_table_next_row_nr = (v_primary_table_next_row_nr+1);",
				"	END IF;",
				"",
			]
			
		for table_name in exploded_table_names:
			exploded_factor = this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR]
			body += \
				[
					"	IF (v_" + table_name + "_next_row_nr IS NULL) THEN",
					"		--",
					"		-- No rows are present in the table. Calculate the minimum",
					"		-- row number by multiplying the primary table next row",
					"		-- number by the exploded factor.",
					"		--",
					"		SET v_" + table_name + "_next_row_nr = (v_primary_table_next_row_nr * " + str(exploded_factor) + ");",
					"	ELSE",
					"		SET v_" + table_name + "_next_row_nr = (v_" + table_name + "_next_row_nr+1);",
					"	END IF;",
					"",
				]
			
		body += \
			[
				"	SELECT",
				"		COALESCE(MIN(partition_nr), -1)",
				"	INTO",
				"		v_pending_partition_nr",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		(state = 0);",
				"",
				"	OPEN resultset1;",
				"END",
				this.getProcedureTrailer(proc_name),
				"",
			]
	
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
	#===========================================================================#
	# Generated the DB2400SQL <<GROUP>>_get_partition_info stored procedure.
	def generateDB2400SQLGetCurrentPartitionInfoProc(this):
		proc_name = this.getObjectName(PROC_GET_CURRENT_PARTITION_INFO)
		
		info_table_name = this.getPartitionInfoTableName()
		
		primary_table = this.config[CFG_PRIMARY_TABLE]
		primary_col = this.config[CFG_TABLES][primary_table][IDX_PARTITION_COLUMN]
		
		exploded_table_names = []
		for table_name in this.config[CFG_TABLES].keys():
			if (this.exploded_tables_map[table_name] == 1):
				exploded_table_names.append(table_name)

		body = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"DYNAMIC RESULT SETS 1",
				"CALLED ON NULL INPUT",
				"BEGIN",
				"	DECLARE v_current_partition_nr         INTEGER;",
				"	DECLARE v_stmt                         VARCHAR(32672);",
				"	DECLARE v_primary_table_next_row_nr    BIGINT;",
			]
				
		for table_name in exploded_table_names:
			body.append("	DECLARE v_" + table_name + "_next_row_nr BIGINT;")

		body += \
			[	
				"	DECLARE v_max_partition_nr             INTEGER;",
				"	DECLARE v_pending_partition_nr         INTEGER;",
				"	DECLARE resultset1 CURSOR WITH RETURN TO CLIENT FOR",
				"	SELECT",
				"		v_primary_table_next_row_nr AS primary_table_next_row_nr,",
			]
					
		for table_name in exploded_table_names:
			body.append("		v_" + table_name + "_next_row_nr AS " + table_name + "_next_row_nr,")

		body += \
			[
				"		min_row_nr,",
				"		max_row_nr,",
				"		refresh_row_nr,",
				"		v_pending_partition_nr",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		(partition_nr = v_max_partition_nr);",
				"",
				"	DECLARE cursor_next_row_nr CURSOR FOR",
				"		v_prepared_stmt;",
				"",
				"	CALL tm_tv_get_current_partition(v_current_partition_nr);",
				"",
				"	SET v_stmt = 'SELECT MAX(" + primary_col + ") FROM " + primary_table + "_'||CHAR(v_current_partition_nr);",
				"	PREPARE v_prepared_stmt FROM v_stmt;",
				"	OPEN cursor_next_row_nr;",
				"	FETCH cursor_next_row_nr INTO v_primary_table_next_row_nr;",
				"	CLOSE cursor_next_row_nr;", 
				"",
			]
			
		for table_name in exploded_table_names:
			exploded_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body += \
				[
					"	SET v_stmt = 'SELECT MAX(" + exploded_col + ") FROM " + table_name + "_'||CHAR(v_current_partition_nr);",
					"	PREPARE v_prepared_stmt FROM v_stmt;",
					"	OPEN cursor_next_row_nr;",
					"	FETCH cursor_next_row_nr INTO v_" + table_name + "_next_row_nr;",
					"	CLOSE cursor_next_row_nr;", 
					"",
				]
		
		body += \
			[
				"	SELECT MAX(partition_nr) INTO	v_max_partition_nr FROM	" + info_table_name + " WHERE (state = 1);",
				"",
				"	IF (v_primary_table_next_row_nr IS NULL) THEN",
				"		--",
				"		-- No rows are present in the primary table. Locate the minimum",
				"		-- allowed row_nr is for the current table.",
				"		--",
				"		SELECT min_row_nr	INTO v_primary_table_next_row_nr FROM " + info_table_name + " WHERE (partition_nr = v_max_partition_nr);",	
				"	ELSE",
				"		SET v_primary_table_next_row_nr = (v_primary_table_next_row_nr+1);",
				"	END IF;",
				"",
			]
			
		for table_name in exploded_table_names:
			exploded_factor = this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR]
			body += \
				[
					"	IF (v_" + table_name + "_next_row_nr IS NULL) THEN",
					"		--",
					"		-- No rows are present in the table. Calculate the minimum",
					"		-- row number by multiplying the primary table next row",
					"		-- number by the exploded factor.",
					"		--",
					"		SET v_" + table_name + "_next_row_nr = (v_primary_table_next_row_nr * " + str(exploded_factor) + ");",
					"	ELSE",
					"		SET v_" + table_name + "_next_row_nr = (v_" + table_name + "_next_row_nr+1);",
					"	END IF;",
					"",
				]
			
		body += \
			[
				"	SELECT",
				"		COALESCE(MIN(partition_nr), -1)",
				"	INTO",
				"		v_pending_partition_nr",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		(state = 0);",
				"",
				"	OPEN resultset1;",
				"END",
				this.getProcedureTrailer(proc_name),
				"",
			]
	
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)						

	#===========================================================================#
	def generateSQLGetCurrentPartitionProc(this):
		proc_name = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		info_table_name = this.getPartitionInfoTableName()

		body = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name,
				"	@current_partition_nr		INT 	OUTPUT",
				"AS",
				"BEGIN",
				"	SELECT @current_partition_nr = NULL",
				"",
				"	SELECT",
				"		@current_partition_nr = MAX(partition_nr)",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		state = 1",
				"END",
				this.getProcedureTrailer(proc_name),
				"",
			]

		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], body)

	#===========================================================================#
	def generateSQLGetPendingPartitionProc(this):
		proc_name = this.getObjectName(PROC_GET_PENDING_PARTITION)
		info_table_name = this.getPartitionInfoTableName()

		body = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name,
				"	@next_partition_nr		INT 	OUTPUT",
				"AS",
				"BEGIN",
				"	SELECT @next_partition_nr = NULL",
				"",
				"	SELECT",
				"		@next_partition_nr = MIN(partition_nr)",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		state = 0",
				"END",
				this.getProcedureTrailer(proc_name),
				"",
			]
		
		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], body)

	#===========================================================================#
	def generateSQLGetPartitionByRowProc(this):
		proc_name = this.getObjectName(PROC_GET_PARTITION_BY_ROW)
		info_table_name = this.getPartitionInfoTableName()

		body = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name,
				"	@row_nr 								BIGINT,",
				"	@partition_nr_str 				VARCHAR(10) OUTPUT",
				"AS",
				"BEGIN",
				"	DECLARE @partition_nr INT",
				"",
				"	SELECT",
				"		@partition_nr = partition_nr FROM " + info_table_name,
				"	WHERE",
				"		@row_nr >= min_row_nr AND",
				"		@row_nr <= max_row_nr AND",
				"		state <= 2",
				"	SET @partition_nr_str = CONVERT(VARCHAR(10), @partition_nr)",
				"END",
				"",
				this.getPrivilegeHeader(proc_name, "EXECUTE", "postapp"),
				"GRANT EXECUTE ON " + proc_name + " TO postapp",
				this.getPrivilegeTrailer(proc_name, "EXECUTE", "postapp"),
				this.getPrivilegeHeader(proc_name, "EXECUTE", "postcfg"),
				"GRANT EXECUTE ON " + proc_name + " TO postcfg",
				this.getPrivilegeTrailer(proc_name, "EXECUTE", "postcfg"),
				this.getPrivilegeHeader(proc_name, "EXECUTE", "postmon"),
				"GRANT EXECUTE ON " + proc_name + " TO postmon",
				this.getPrivilegeTrailer(proc_name, "EXECUTE", "postmon"),
				"",
				this.getProcedureTrailer(proc_name),
				"",
         ]

		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], body)
		
	#===========================================================================#
	# Subclasses should override this method to generate a custom stored 
	# procedure to retrieve the partition size.
	def generateGetPartitionSizeProcs(this):
		this.generateSQLGetPartitionSizeProc()
		
	#---------------------------------------------------------------------------#
	def generateSQLGetPartitionSizeProc(this):
		proc_name = this.getObjectName(PROC_GET_PARTITION_SIZE)
		default_size = str(this.config[CFG_DEFAULT_PART_SIZE])
		system_property = this.config[CFG_PART_SIZE_PROP]
		
		header = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name,
				"	@partition_size INT OUTPUT",
				"AS",
				"BEGIN"
			]
		
		if (this.config[CFG_PART_SIZE_PROP] is not None):
			body = \
				[
					"	--",
					"	-- Returns the size of each partition using the system",
					"	-- property " + system_property + ". This property should be",
					"	-- specified in the cfg_system_properties table. If the ",
					"	-- property is not set, a default value of " + default_size + " will",
					"	-- be used.",
					"	--",
					"",
					"	DECLARE @partition_size_str VARCHAR(20)",
					"",
					"	SELECT TOP 1",
					"		  @partition_size_str = value",
					"	FROM",
					"		cfg_system_properties",
					"	WHERE",
					"		property='" + system_property + "' AND enabled = 1",
					"",
					"	IF (DBO.PDF_ISNUMERIC(@partition_size_str) = 1)",
					"	BEGIN",
					"		SELECT @partition_size = CONVERT(INT, @partition_size_str)",
					"",
					"		IF (@partition_size <= 0)",
					"			SELECT @partition_size = " + default_size,
					"	END",
					"	ELSE",
					"	BEGIN",
					"		SELECT @partition_size = " + default_size,
					"	END"
				]
		else:
			body = \
				[
					"	SELECT @partition_size = " + default_size
				]

		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				"",
			]

		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE],  TSQLParserTools.Coalesce((header, body, trailer)))

	#===========================================================================#
	# Generates the stored procedures used to add the correct constraints to the
	# underlying partition tables. These constraints ensure that the correct
	# identity values are added to each of the underlying partition tables.
	#
	# Because of differences in the various implementations these stored 
	# procedures are generated for each platform.
	def generateAddConstraintsProcs(this):
		this.generateTSQLAddConstraintsProc()
		this.generatePLSQLAddConstraintsProc()
		this.generateDB2SQLAddConstraintsProc()
		this.generateDB2400SQLAddConstraintsProc()
		
	#===========================================================================#
	def generateTSQLAddConstraintsProc(this):
		proc_name = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)

		header = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name,
				"	@partition_nr 			VARCHAR(10),",
				"	@min_row_nr	 			BIGINT,",
				"	@max_row_nr	 			BIGINT",
			]

		for table_name in this.config[CFG_TABLES].keys():
			if (this.exploded_tables_map[table_name] == 1):
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				header[-1] = header[-1] + ","
				header.append("	@min_" + exploded_id_col + "		BIGINT,")
				header.append("	@max_" + exploded_id_col + "		BIGINT")
			
		body = \
			[
				"AS",
				"BEGIN",
				"	DECLARE @str_min_row_nr VARCHAR(30)",
				"	DECLARE @str_max_row_nr VARCHAR(30)",
				"	SELECT @str_min_row_nr = CONVERT(VARCHAR(30), @min_row_nr)",
				"	SELECT @str_max_row_nr = CONVERT(VARCHAR(30), @max_row_nr)",
				""
			]
			
		for table_name in this.config[CFG_TABLES].keys():
			partition_col = this.config[CFG_TABLES][table_name][IDX_PARTITION_COLUMN]
			if (this.exploded_tables_map[table_name] == 0):
				table_lines = \
					[
						"	EXEC",
						"	('",
						"		ALTER TABLE " + table_name + "_' + @partition_nr + '",
						"			ADD CONSTRAINT " + table_name + "_' + @partition_nr + '_part_range CHECK",
						"				((" + partition_col + " >= CONVERT(BIGINT, ' + @str_min_row_nr + ')) AND",
						"				(" + partition_col + " <= CONVERT(BIGINT, ' + @str_max_row_nr + ')))",
						"	')",
						""
					]
			else:
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				table_lines = \
					[
						"	DECLARE @str_min_" + exploded_id_col + " VARCHAR(30)",
						"	DECLARE @str_max_" + exploded_id_col + " VARCHAR(30)",
						"	SELECT @str_min_" + exploded_id_col + " = CONVERT(VARCHAR(30), @min_" + exploded_id_col + ")",
						"	SELECT @str_max_" + exploded_id_col + " = CONVERT(VARCHAR(30), @max_" + exploded_id_col + ")",
						"",
						"	EXEC",
						"	('",
						"		ALTER TABLE " + table_name + "_' + @partition_nr + '",
						"			ADD CONSTRAINT " + table_name + "_' + @partition_nr + '_part_range CHECK",
						"				((" + exploded_id_col + " >= CONVERT(BIGINT, ' + @str_min_" + exploded_id_col + " + ')) AND",
						"				(" + exploded_id_col + " <= CONVERT(BIGINT, ' + @str_max_" + exploded_id_col + " + ')))",
						"	')",
						""
					]
			body = TSQLParserTools.Coalesce((body, table_lines))
			
		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		lines = TSQLParserTools.Coalesce((header, body, trailer))
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], lines)

	#---------------------------------------------------------------------------#
	def generatePLSQLAddConstraintsProc(this):
		proc_name = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)

		header = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"	(v_partition_nr 			VARCHAR2,",
				"	v_min_row_nr	 			NUMBER,",
				"	v_max_row_nr	 			NUMBER",
			]

		expanded_locals = []

		for table_name in this.config[CFG_TABLES].keys():
			if (this.exploded_tables_map[table_name] == 1):
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				header[-1] = header[-1] + ","
				header.append("		v_min_" + exploded_id_col + "		NUMBER,")
				header.append("		v_max_" + exploded_id_col + "		NUMBER")
				expanded_locals.append("	v_str_max_" + exploded_id_col + " 				VARCHAR2(30);")
		header[-1] = header[-1] + ")"

		header.append( \
			[
				"AS",
				"	v_str_max_row_nr						VARCHAR2(30);",
				"	v_stmt									VARCHAR2(32672);",
			])
			
		body = \
			[
				"BEGIN",
				"	--",
				"	-- Create an appropriate partition. Note: The first partition is created along with the",
				"	-- table, so we only need to do this if this is _not_ the first partition.",
				"	--",
				"	IF (v_partition_nr = 1) THEN",
				"		RETURN;",
				"	END IF;",
				"",
				"	v_str_max_row_nr  := CAST(v_max_row_nr AS VARCHAR2);",
				""
			]

		for table_name in this.config[CFG_TABLES].keys():
			partition_col = this.config[CFG_TABLES][table_name][IDX_PARTITION_COLUMN]
			if (this.exploded_tables_map[table_name] == 0):
				body2 = \
					[
						"	EXECUTE IMMEDIATE('",
						"	ALTER TABLE " + table_name,
						"		ADD PARTITION " + table_name + "_' || v_partition_nr || ' VALUES LESS THAN (' || v_str_max_row_nr || ')",
						"	');",
						""
					]
			else:
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				body2 = \
					[
						"	v_str_max_" + exploded_id_col + " := CAST(v_max_" + exploded_id_col + " AS VARCHAR2);",
						"",
						"	EXECUTE IMMEDIATE('",
						"	ALTER TABLE " + table_name,
						"		ADD PARTITION " + table_name + "_' || v_partition_nr || ' VALUES LESS THAN (' || v_str_max_" + exploded_id_col + " || ')",
						"	');",
						""
					]
			body = TSQLParserTools.Coalesce((body, body2))
			
		trailer = \
			[
				"END;",
				this.getProcedureTrailer(proc_name),
				""
			]

		lines = TSQLParserTools.Coalesce((header, expanded_locals, body, trailer))
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], lines)

	#---------------------------------------------------------------------------#
	def generateDB2SQLAddConstraintsProc(this):
		proc_name = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)

		header = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name + "(",
				"	v_partition_nr 			VARCHAR(10),",
				"	v_min_row_nr	 			BIGINT,",
				"	v_max_row_nr	 			BIGINT",
			]

		expanded_locals = []

		for table_name in this.config[CFG_TABLES].keys():
			if (this.exploded_tables_map[table_name] == 1):
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				header[-1] = header[-1] + ","
				header.append("	v_min_" + exploded_id_col + "		BIGINT,")
				header.append("	v_max_" + exploded_id_col + "		BIGINT")
			
		body = \
			[
				")",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_stmt VARCHAR(32672);",
				"	DECLARE v_str_min_row_nr VARCHAR(30);",
				"	DECLARE v_str_max_row_nr VARCHAR(30);",
				"	DECLARE v_mod_partition_nr_str VARCHAR(10);",
			]
		
		exploded_locals = []
		for table_name in this.config[CFG_TABLES].keys():
			partition_col = this.config[CFG_TABLES][table_name][IDX_PARTITION_COLUMN]
			if (this.exploded_tables_map[table_name] != 0):
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				exploded_locals.append("	DECLARE v_str_min_" + exploded_id_col + " VARCHAR(30);")
				exploded_locals.append("	DECLARE v_str_max_" + exploded_id_col + " VARCHAR(30);")

		init_lines = \
			[
				"",
				"	SET v_str_min_row_nr = RTRIM(CHAR(v_min_row_nr));",
				"	SET v_str_max_row_nr = RTRIM(CHAR(v_max_row_nr));",
				"	SET v_mod_partition_nr_str = CAST(RTRIM(CHAR(MOD(CAST(v_partition_nr AS INTEGER), 100))) AS VARCHAR(10));",
				""
			]
			
		body = TSQLParserTools.Coalesce((body, exploded_locals, init_lines))
			
		for table_name in this.config[CFG_TABLES].keys():
			partition_col = this.config[CFG_TABLES][table_name][IDX_PARTITION_COLUMN]
			if (this.exploded_tables_map[table_name] == 0):
				table_lines = \
					[
						"",
						"	SET v_stmt = ",
						"		'		ALTER TABLE " + table_name + "_' || v_partition_nr || '' || ",
						"		'			ADD CONSTRAINT " + this.getShortSynonym(table_name) + "_' || v_mod_partition_nr_str || '_rc CHECK ' || ",
						"		'				((" + partition_col + " >= ' || v_str_min_row_nr || ') AND ' || ",
						"		'		(" + partition_col + " <= ' || v_str_max_row_nr || '))';",
						"",
						"	EXECUTE IMMEDIATE v_stmt;"
					]
			else:
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				table_lines = \
					[
						"",
						"	SET v_str_min_" + exploded_id_col + " = RTRIM(CHAR(v_min_" + exploded_id_col + "));",
						"	SET v_str_max_" + exploded_id_col + " = RTRIM(CHAR(v_max_" + exploded_id_col + "));",
						"",
						"	SET v_stmt = ",
						"		'	ALTER TABLE " + table_name + "_' CONCAT v_partition_nr CONCAT ' ' || ",
						"		'		ADD CONSTRAINT " + this.getShortSynonym(table_name) + "_' CONCAT v_mod_partition_nr_str CONCAT '_rc CHECK ' || ",
						"		'			((" + exploded_id_col + " >= ' CONCAT v_str_min_" + exploded_id_col + " CONCAT ') AND ' || ",
						"		'		(" + exploded_id_col + " <= ' CONCAT v_str_max_" + exploded_id_col + " CONCAT '))';",
						"",
						"	EXECUTE IMMEDIATE v_stmt;"
					]
					
			body = TSQLParserTools.Coalesce((body, table_lines))
			
		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		lines = TSQLParserTools.Coalesce((header, body, trailer))
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], lines)
	
	#---------------------------------------------------------------------------#
	def generateDB2400SQLAddConstraintsProc(this):
		proc_name = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)

		header = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name + "(",
				"	v_partition_nr 			VARCHAR(10),",
				"	v_min_row_nr	 			BIGINT,",
				"	v_max_row_nr	 			BIGINT",
			]

		expanded_locals = []

		for table_name in this.config[CFG_TABLES].keys():
			if (this.exploded_tables_map[table_name] == 1):
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				header[-1] = header[-1] + ","
				header.append("	v_min_" + exploded_id_col + "		BIGINT,")
				header.append("	v_max_" + exploded_id_col + "		BIGINT")
			
		body = \
			[
				")",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_stmt VARCHAR(32672);",
				"	DECLARE v_str_min_row_nr VARCHAR(30);",
				"	DECLARE v_str_max_row_nr VARCHAR(30);",
			]

		exploded_locals = []
		for table_name in this.config[CFG_TABLES].keys():
			partition_col = this.config[CFG_TABLES][table_name][IDX_PARTITION_COLUMN]
			if (this.exploded_tables_map[table_name] != 0):
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				exploded_locals.append("	DECLARE v_str_min_" + exploded_id_col + " VARCHAR(30);")
				exploded_locals.append("	DECLARE v_str_max_" + exploded_id_col + " VARCHAR(30);")

		init_lines = \
			[
				"",
				"	SET v_str_min_row_nr = RTRIM(CHAR(v_min_row_nr));",
				"	SET v_str_max_row_nr = RTRIM(CHAR(v_max_row_nr));",
			]
			
		body = TSQLParserTools.Coalesce((body, exploded_locals, init_lines))

		for table_name in this.config[CFG_TABLES].keys():
			partition_col = this.config[CFG_TABLES][table_name][IDX_PARTITION_COLUMN]
			if (this.exploded_tables_map[table_name] == 0):
				table_lines = \
					[
						"",
						"	SET v_stmt = ",
						"		'ALTER TABLE " + table_name + "_' || v_partition_nr || '' || ",
						"		'	ADD CONSTRAINT " + this.getShortSynonym(table_name) + "_' || v_partition_nr || '_rc CHECK ' || ",
						"		'		((" + partition_col + " >= ' || v_str_min_row_nr || ') AND ' || ",
						"		'		(" + partition_col + " <= ' || v_str_max_row_nr || '))';",
						"",
						"	EXECUTE IMMEDIATE v_stmt;"
					]
			else:
				exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
				table_lines = \
					[
						"",
						"	SET v_str_min_" + exploded_id_col + " = RTRIM(CHAR(v_min_" + exploded_id_col + "));",
						"	SET v_str_max_" + exploded_id_col + " = RTRIM(CHAR(v_max_" + exploded_id_col + "));",
						"",
						"	SET v_stmt = ",
						"		'ALTER TABLE " + table_name + "_' CONCAT v_partition_nr CONCAT ' ' || ",
						"		'	ADD CONSTRAINT " + this.getShortSynonym(table_name) + "_' CONCAT v_partition_nr CONCAT '_rc CHECK ' || ",
						"		'		((" + exploded_id_col + " >= ' CONCAT v_str_min_" + exploded_id_col + " CONCAT ') AND ' || ",
						"		'		(" + exploded_id_col + " <= ' CONCAT v_str_max_" + exploded_id_col + " CONCAT '))';",
						"",
						"	EXECUTE IMMEDIATE v_stmt;"
					]
					
			body = TSQLParserTools.Coalesce((body, table_lines))
			
		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				"",
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, body, trailer)))

	#===========================================================================#
	# Generate the stored procedures used to create a new partition consisting
	# of a new underlying table and any associated stored procedures.
	def generateCreationProcs(this):
		for table_name in this.template_tables.keys():
			table = this.template_tables[table_name]
			dependencies = []
			
			partition_column = this.config[CFG_TABLES][table_name][IDX_PARTITION_COLUMN]
			
			this.generateTSQLCreateTable(table, partition_column, dependencies)
			this.generatePLSQLCreateTable(table, partition_column, dependencies)
			this.generateDB2SQLCreateTable(table, partition_column, dependencies)
			this.generateDB2400SQLCreateTable(table, partition_column, dependencies)

		this.generateTSQLCreatePartitionProc()
		this.generatePLSQLCreatePartitionProc()
		this.generateDB2SQLCreatePartitionProc()
		this.generateDB2400SQLCreatePartitionProc()

		this.generateTSQLCreatePendingProc()
		this.generatePLSQLCreatePendingProc()
		this.generateDB2SQLCreatePendingProc()
		this.generateDB2400SQLCreatePendingProc()

		this.generateSQLPreparePendingProc()

		this.generateTSQLActivatePendingProc()
		this.generatePLSQLActivatePendingProc()
		this.generateDB2SQLActivatePendingProc()
		this.generateDB2400SQLActivatePendingProc()

	#---------------------------------------------------------------------------#
	def generateTSQLCreateTable(this, table, partition_column, dependencies=[]):
		table_name = table.getName()
		proc_name = this.getObjectName(PROC_CREATE_SPECIFIC_TABLE, table_name)
		table.setRenderIdentityFn(0)
		tsql = string.split(table.toTSQLString(), "\n")

		(hook_lines, hook_dependencies) = this.generateTSQLCreateSpecificTableProcHook(0, table)
		dependencies = dependencies + hook_dependencies
		
		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name,
				"	@partition_nr    VARCHAR(10)",
			]
			
		if (this.exploded_tables_map[table_name] == 1):
			header[-1] = header[-1] + ","				
			header.append("	@identity_seed   BIGINT")
			
		short_table_name = this.getShortenedName(table_name)

		new_tsql = \
			[
				"AS",
				"BEGIN",
				"	DECLARE @table_name VARCHAR(50)",
				"	DECLARE @short_table_name VARCHAR(50)",
				"	SELECT @table_name = '" + table_name + "_' + @partition_nr",
				"	SELECT @short_table_name = '" + short_table_name +"_' + @partition_nr",			
				"",
				"	-- If the table exist, do not proceed any further.",
				"	IF (dbo.PDF_TABLE_EXISTS(NULL, @table_name) = 1)",
				"	BEGIN",
				"		RETURN",
				"	END",
		      "",
				"	-- Ensure that the ANSI_PADDING is set to ON.",
				"	SET ANSI_PADDING ON",
				"",
			]
			
		table_defn = this.parameterizeTableName(tsql, table_name, "' + @table_name + '")
		table_defn = this.parameterizeTableName(table_defn, short_table_name, "'+ @short_table_name + '")
		
		new_tsql = this.convertSQLToDynamicSQL(table_name, "TSQL", None, table_defn, new_tsql)

		for line in hook_lines:
			new_tsql.append(line)
		
		trailer = \
			[
			"END",
			"",
			this.getProcedureTrailer(proc_name),
			""
			]
		
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, new_tsql, trailer)))
		
	#---------------------------------------------------------------------------#
	def generatePLSQLCreateTable(this, table, partition_column, dependencies=[]):
		table_name = table.getName()
		table_name_upper = string.upper(table_name)
		proc_name = this.getObjectName(PROC_CREATE_SPECIFIC_TABLE, table_name)
		proc_get_part_size = this.getObjectName(PROC_GET_PARTITION_SIZE)
		plsql = string.split(table.toPLSQLString(), "\n")
		
		(hook_lines, hook_dependencies) = this.generatePLSQLCreateSpecificTableProcHook(0, table)
		dependencies = dependencies + hook_dependencies
		
		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"	(v_partition_nr  IN VARCHAR2"
			]

		if (this.exploded_tables_map[table_name] == 1):
			header[-1] = header[-1] + ","
			header.append("	v_identity_seed  IN NUMBER")
		header[-1] = header[-1] + ")"

		new_plsql = \
			[
				"AS",
				"	v_partition_size				NUMBER(19,0);",
				"	v_row_count						INT;",
				"	v_table_name					VARCHAR2(50);",
				"   v_stmt							VARCHAR2(32672);",
				"BEGIN",
				"	v_table_name  := '" + table_name + "_' || v_partition_nr;",
				"",
				"	--",
				"	-- Check whether this table already exists",
				"	--",
				"	BEGIN",
				"		SELECT 1 INTO v_row_count FROM DUAL WHERE",
				"			EXISTS (SELECT * FROM user_tables WHERE table_name = '" + table_name_upper + "');",
				"	EXCEPTION",
				"		WHEN NO_DATA_FOUND THEN v_row_count := 0;",
				"	END;",
				"	IF (v_row_count = 1)	THEN",
				"		RETURN;",
				"	END IF;",
				"",
				"	-- Get the partition size for the initial partition",
				"	" + proc_get_part_size + "(v_partition_size);",
				""
			]
			
		plsql_partition_clause = this.getPLSQLTablePartitionClause(table_name, partition_column)
		
		new_plsql = this.convertSQLToDynamicSQL(table_name, "PLSQL", plsql_partition_clause, plsql, new_plsql)		
		for line in hook_lines:
			new_plsql.append(line)
	
		trailer = \
			[
				"END;",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, new_plsql, trailer)))

	#---------------------------------------------------------------------------#
	def generateDB2SQLCreateTable(this, table, partition_column, dependencies=[]):
		table_name = table.getName()
		table_name_upper = string.upper(table_name)
		proc_name = this.getObjectName(PROC_CREATE_SPECIFIC_TABLE, table_name)
		proc_get_part_size = this.getObjectName(PROC_GET_PARTITION_SIZE)
		db2sql = string.split(table.toDB2String(), "\n")
		
		short_table_name = this.getShortenedName(table_name)

		(hook_lines, hook_dependencies) = this.generateDB2SQLCreateSpecificTableProcHook(0, table)
		dependencies = dependencies + hook_dependencies
		
		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name + "(",
				"	v_partition_nr    VARCHAR(10)",
			]
			
		if (this.exploded_tables_map[table_name] == 1):
			header[-1] = header[-1] + ","				
			header.append("	v_identity_seed   BIGINT")

		new_db2sql = \
			[
				")",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_table_name VARCHAR(50);",
				"	DECLARE v_short_table_name VARCHAR(50);",
				"	DECLARE v_stmt VARCHAR(32672);",
				"	DECLARE v_tablespace_str VARCHAR(100);",
				"	DECLARE v_partition_size BIGINT;",	 
				"	DECLARE v_mod_partition_str VARCHAR(10);",
				""
			]
			
		new_db2sql_body = \
			[
				"	SET v_mod_partition_str = CAST(RTRIM(CHAR(MOD(CAST(v_partition_nr AS INTEGER), 100))) AS VARCHAR(10));",
				"	SET v_table_name = '" + table_name + "_' || v_partition_nr;",
				"	SET v_short_table_name 	= '" + short_table_name + "_' || v_mod_partition_str;",			
				"",
				"	IF (PDF_TABLE_EXISTS(CURRENT SCHEMA, '" + table_name_upper + "_' || v_partition_nr) = 1) THEN",
				"		--This table has already been created",
				"		RETURN 0;",
				"	END IF;",
		      ""
			]

		(hook_lines1, hook_dependencies) = this.generateDB2SQLCreateSpecificTableProcHook(2, table)
		for line in hook_lines1:
			new_db2sql.append(line)
			
		# Append SQL procedure body after all 'DECLARE' statements
		for line in new_db2sql_body:
			new_db2sql.append(line)
			
		(hook_lines1, hook_dependencies) = this.generateDB2SQLCreateSpecificTableProcHook(1, table)
		for line in hook_lines1:
			new_db2sql.append(line)
				
		# First replace the short table name as the long table name may be a substring of the
		# short table name. Confused? This is to facilitate a horrible hack implemented in the
		# Transaction Manager transaction table partitioned table implementation for HEAT 27079.
		table_defn = this.parameterizeTableName(db2sql, short_table_name, "'|| v_short_table_name ||'")
		table_defn = this.parameterizeTableName(table_defn, table_name, "'|| v_table_name ||'")
		
		new_db2sql = this.convertSQLToDynamicSQL(table_name, "DB2SQL", None, table_defn, new_db2sql)

		new_db2sql = this.appendTableSpace(new_db2sql)

		for line in hook_lines:
			new_db2sql.append(line)
		
		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, new_db2sql, trailer)))
		
	#---------------------------------------------------------------------------#
	def generateDB2400SQLCreateTable(this, table, partition_column, dependencies=[]):
		table_name = table.getName()
		table_name_upper = string.upper(table_name)
		proc_name = this.getObjectName(PROC_CREATE_SPECIFIC_TABLE, table_name)
		proc_get_part_size = this.getObjectName(PROC_GET_PARTITION_SIZE)
		db2400sql = string.split(table.toDB2400String(), "\n")
		
		short_table_name = this.getShortenedName(table_name)

		(hook_lines, hook_dependencies) = this.generateDB2400SQLCreateSpecificTableProcHook(0, table)
		dependencies = dependencies + hook_dependencies
		
		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name + "(",
				"	v_partition_nr    VARCHAR(10)",
			]
			
		if (this.exploded_tables_map[table_name] == 1):
			header[-1] = header[-1] + ","				
			header.append("	v_identity_seed   BIGINT")

		new_db2400sql = \
			[
				")",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_table_name VARCHAR(50);",
				"	DECLARE v_short_table_name VARCHAR(50);",
				"	DECLARE v_stmt VARCHAR(32672);",
				"	DECLARE v_partition_size BIGINT;",
				"",
				"	IF (PDF_TABLE_EXISTS(CURRENT SCHEMA, '" + table_name_upper + "_' || v_partition_nr) = 1) THEN",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	SET v_table_name = '" + table_name + "_' || v_partition_nr;",
				"	SET v_short_table_name = '" + short_table_name + "_' || v_partition_nr;",
				""
			]
		table_defn = this.parameterizeTableName(db2400sql, table_name, "' || v_table_name || '")
		table_defn = this.parameterizeTableName(table_defn, short_table_name, "' || v_short_table_name || '")
		
		(hook_lines_custom, hook_dependencies) = this.generateDB2400SQLCreateSpecificTableProcHook(1, table)
		for line in hook_lines_custom:
			new_db2400sql.append(line)
			
					
		new_db2400sql = this.convertSQLToDynamicSQL(table_name, "DB2400SQL", None, table_defn, new_db2400sql)

		for line in hook_lines:
			new_db2400sql.append(line)
		
		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, new_db2400sql, trailer)))
		
	#===========================================================================#
	def generateTSQLCreatePartitionProc(this):
		proc_name = this.getObjectName(PROC_CREATE_PARTITION)

		dependencies = \
			[
				this.getObjectName(PROC_CREATE_PARTITION_TABLES),
				this.getObjectName(PROC_CREATE_PARTITION_PROCS),
			]
		dependencies = dependencies + this.generateTSQLCreatePartitionProcHook(0)

		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name,
				"	@partition_nr					VARCHAR(10)",
			]

		for table_name in this.exploded_table_names:
			header[-1] = header[-1] + ","
			header.append("	@" + table_name + "_seed			BIGINT")
						
		body = \
			[
				"AS",
				"BEGIN",
			]
			
		for line in this.generateTSQLCreatePartitionProcHook(1):
			body.append(line)
			
		for table_name in this.template_tables.keys():
			proc_create_table = this.getObjectName(PROC_CREATE_SPECIFIC_TABLE, table_name)
			if (this.exploded_tables_map[table_name] == 0):
				body.append("	EXEC " + proc_create_table + " @partition_nr")
			else:
				seed_var = "@" + table_name + "_seed"
				body.append("	EXEC " + proc_create_table + " @partition_nr, " + seed_var + "")
		
		for line in this.generateTSQLCreatePartitionProcHook(2):
			body.append(line)
			
		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, body, trailer)))
		
	#===========================================================================#
	def generatePLSQLCreatePartitionProc(this):
		proc_name = this.getObjectName(PROC_CREATE_PARTITION)

		dependencies = \
			[
				this.getObjectName(PROC_CREATE_PARTITION_TABLES),
			]
		
		dependencies = dependencies + this.generatePLSQLCreatePartitionProcHook(0)

		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"(",
				"	v_partition_nr					VARCHAR2",
			]

		for table_name in this.exploded_table_names:
			header[-1] = header[-1] + ","
			header.append("	v_" + table_name + "_seed			NUMBER")
						
		body = \
			[
				")",
				"IS",
				"BEGIN",
			]
			
		for line in this.generatePLSQLCreatePartitionProcHook(1):
			body.append(line)
			
		for table_name in this.template_tables.keys():
			proc_create_table = this.getObjectName(PROC_CREATE_SPECIFIC_TABLE, table_name)
			if (this.exploded_tables_map[table_name] == 0):
				body.append(proc_create_table + "(v_partition_nr);")
			else:
				seed_var = "v_" + table_name + "_seed"
				body.append(proc_create_table + "(v_partition_nr, " + seed_var + ");")
		
		for line in this.generatePLSQLCreatePartitionProcHook(2):
			body.append(line)
			
		trailer = \
			[
				"END;",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, body, trailer)))
		
	#===========================================================================#
	def generateDB2SQLCreatePartitionProc(this):
		proc_name = this.getObjectName(PROC_CREATE_PARTITION)

		dependencies = \
			[
				this.getObjectName(PROC_CREATE_PARTITION_TABLES),
				this.getObjectName(PROC_CREATE_PARTITION_PROCS),
			]

		for table_name in this.template_tables.keys():
			proc_create_table = this.getObjectName(PROC_CREATE_SPECIFIC_TABLE, table_name)
			dependencies.append(proc_create_table)
		dependencies = dependencies + this.generateDB2SQLCreatePartitionProcHook(0)

		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name,
				"(",
				"	IN v_partition_nr					VARCHAR(10)",
			]

		for table_name in this.exploded_table_names:
			header[-1] = header[-1] + ","
			header.append("	IN v_" + table_name + "_seed			BIGINT")
						
		body = \
			[
				")",
				"LANGUAGE SQL",
				"DYNAMIC RESULT SETS 0",
				"CALLED ON NULL INPUT",
				"BEGIN",
			]
			
		for line in this.generateDB2SQLCreatePartitionProcHook(1):
			body.append(line)
			
		for table_name in this.template_tables.keys():
			proc_create_table = this.getObjectName(PROC_CREATE_SPECIFIC_TABLE, table_name)
			if (this.exploded_tables_map[table_name] == 0):
				body.append("	CALL " + proc_create_table + "(v_partition_nr);")
			else:
				seed_var = "v_" + table_name + "_seed"
				body.append("	CALL " + proc_create_table + "(v_partition_nr, " + seed_var + ");")
		
		for line in this.generateDB2SQLCreatePartitionProcHook(2):
			body.append(line)
			
		trailer = \
			[
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, body, trailer)))
		
	#===========================================================================#
	def generateDB2400SQLCreatePartitionProc(this):
		proc_name = this.getObjectName(PROC_CREATE_PARTITION)
		
		dependencies = \
			[
				this.getObjectName(PROC_CREATE_PARTITION_TABLES),
			]

		dependencies = dependencies + this.generateDB2400SQLCreatePartitionProcHook(0)

		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name,
				"(",
				"	IN v_partition_nr					VARCHAR(10)",
			]

		for table_name in this.exploded_table_names:
			header[-1] = header[-1] + ","
			header.append("	IN v_" + table_name + "_seed			BIGINT")
						
		body = \
			[
				")",
				"LANGUAGE SQL",
				"DYNAMIC RESULT SETS 0",
				"CALLED ON NULL INPUT",
				"BEGIN",
			]
			
		for line in this.generateDB2400SQLCreatePartitionProcHook(1):
			body.append(line)
			
		for table_name in this.template_tables.keys():
			proc_create_table = this.getObjectName(PROC_CREATE_SPECIFIC_TABLE, table_name)
			if (this.exploded_tables_map[table_name] == 0):
				body.append("	CALL " + proc_create_table + "(v_partition_nr);")
			else:
				seed_var = "v_" + table_name + "_seed"
				body.append("	CALL " + proc_create_table + "(v_partition_nr, " + seed_var + ");")
		
		for line in this.generateDB2400SQLCreatePartitionProcHook(2):
			body.append(line)
			
		trailer = \
			[
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, body, trailer)))
		
	#===========================================================================#
	def generateTSQLCreatePendingProc(this):
		proc_name = this.getObjectName(PROC_CREATE_PENDING)
		info_table_name = this.getPartitionInfoTableName()
		proc_partition_size = this.getObjectName(PROC_GET_PARTITION_SIZE)
		proc_current_partition = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		proc_create_partition = this.getObjectName(PROC_CREATE_PARTITION)
		proc_add_constraints = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)
		small_part_size = str(this.config[CFG_SMALL_PART_SIZE])

		header = \
			[
				this.getProcedureHeader(proc_name, [proc_partition_size, proc_current_partition, proc_create_partition]),
				"CREATE PROCEDURE " + proc_name,
				"	@num_partitions				INT,",
				"	@num_partitions_created	INT OUTPUT",
				"AS",
				"BEGIN",
				"	--",
				"	-- Only continue if there are no partitions in a pre-prepared ",
				"	-- (state=0) or in the process of being prepared (state = -1).",
				"	--",
				"	DECLARE @existing_partitions INT",
				"	SELECT @existing_partitions=COUNT(*) FROM "+info_table_name+" WHERE state IN (-1,0)",
				"	IF (@existing_partitions >= @num_partitions)",
				"	BEGIN",
				"		SELECT @num_partitions_created = 0",
				"		RETURN",
				"	END",
				"",
				"	DECLARE @partitions_to_create INT",
				"	SELECT @partitions_to_create = @num_partitions - @existing_partitions",
				"	SELECT @num_partitions_created = @partitions_to_create",
				"",
				"	-- Read the size of a partition",
				"	DECLARE @partition_size BIGINT",
				"	EXEC " + proc_partition_size + " @partition_size = @partition_size OUTPUT",
				"",
				"	DECLARE @last_partition_nr INT",
				"",
				"	DECLARE @next_partition_nr INT",
				"	DECLARE @min_row_nr BIGINT",
				"	DECLARE @max_row_nr BIGINT",
				"	DECLARE @refresh_row_nr BIGINT",
				"",
				"	WHILE (@partitions_to_create > 0)",
				"	BEGIN",
				"			-- Get the last partition id",
				"		SELECT ",
				"			@last_partition_nr = MAX(partition_nr)",
				"		FROM",
				"			"+info_table_name,
				"		WHERE",
				"			state IN (-1,0,1) -- being created, pre-prepared or current",
				"",
				"		-- Calculate the next partition number and its max, min and refresh", 
				"		-- row numbers. The refresh row number refers to the number of rows",
				"		-- in the partitioned table when the next partition should be prepated.",
				"		IF (@last_partition_nr IS NULL)",
				"		BEGIN",
				"			SELECT @next_partition_nr = 1",
				"",
				"			SELECT",
				"				@min_row_nr = 1,",
				"				@max_row_nr = @partition_size-1",
				"		END",
				"		ELSE",
				"		BEGIN",
				"			SELECT @next_partition_nr = @last_partition_nr + 1",
				"",
				"		SELECT",
				"			@min_row_nr = (max_row_nr + 1),",
				"			@max_row_nr = (max_row_nr + @partition_size)",
				"		FROM",
				"			" + info_table_name,
				"		WHERE",
				"			partition_nr = @last_partition_nr",
				"		END",
				"",
				"		-- If the table size is greater than " + small_part_size + " rows,",
				"		--	the refresh will happen when the table reaches " + small_part_size + ".",
				"		-- Else refreshing of the current views will happen half way between switching",
				"		-- to a new table set.",
				"		IF (@partition_size > " + small_part_size + ")",
				"		BEGIN",
				"			SELECT @refresh_row_nr = @min_row_nr + " + small_part_size,
				"		END",
				"		ELSE",
				"		BEGIN",
				"			SELECT @refresh_row_nr = (@max_row_nr + @min_row_nr) / 2",
				"		END",
				""
			]
			
		body = []
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			exploded_factor = str(this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR])
			exploded_factor_less1 = str(this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR]-1)
			body.append("	DECLARE @min_" + exploded_id_col + " BIGINT")
			body.append("	DECLARE @max_" + exploded_id_col + " BIGINT")
			body.append("	SELECT @min_" + exploded_id_col + " = (@min_row_nr * " + exploded_factor + ")")
			body.append("	-- Multiplication factor -1 so that no gaps in ranges")
			body.append("	SELECT @max_" + exploded_id_col + " = (@max_row_nr * " + exploded_factor + ") + " + exploded_factor_less1)
			body.append("")
		
		body2 = \
			[
				"		DECLARE @next_partition_nr_str VARCHAR(10)",
				"		SELECT @next_partition_nr_str = CONVERT(VARCHAR(10), @next_partition_nr)",
				"",
				"		-- Create an entry in this table so that we don't have a problem with two threads creating the",
				"		-- tables at the same time (this will bomb if somebody else is also trying to insert an entry",
				"		-- with this partition_nr).",
				"		INSERT INTO	" + info_table_name + "(",
				"			partition_nr,",
				"			min_row_nr,",
				"			max_row_nr,",
				"			refresh_row_nr,",
				"			creation_date,",
				"			start_date,",
				"			end_date,",
				"			state)",
				"		VALUES(",
				"			@next_partition_nr,",
				"			@min_row_nr,",
				"			@max_row_nr,",
				"			@refresh_row_nr,",
				"			GETDATE(),",
				"			NULL,",
				"			NULL,",
				"			-1)",
				"",
				"		-- Create the partition",
				"		EXEC " + proc_create_partition,
				"			@next_partition_nr_str"
			]
			
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body2[-1] = body2[-1] + ","
			body2.append("			@min_" + exploded_id_col)
			
		body3 = \
			[
				"",
				"		-- Create the constraints (needed for the views)",
				"		EXEC " + proc_add_constraints, 
				"			@next_partition_nr_str,",
				"			@min_row_nr,",
				"			@max_row_nr"
			]
		
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body3[-1] = body3[-1] + ","
			body3.append("			@min_" + exploded_id_col + ",")
			body3.append("			@max_" + exploded_id_col)
			
		trailer = \
			[
				"",
				"		-- Indicate that the tables have now been properly prepared.",
				"		UPDATE",
				"			" + info_table_name,
				"		SET",
				"			state = 0",
				"		WHERE",
				"			partition_nr = @next_partition_nr",
				"		SELECT @partitions_to_create = @partitions_to_create - 1",
				"	END",
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		lines = TSQLParserTools.Coalesce((header, body, body2, body3, trailer))
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], lines)
		
	#---------------------------------------------------------------------------#
	def generatePLSQLCreatePendingProc(this):
		proc_name = this.getObjectName(PROC_CREATE_PENDING)
		info_table_name = this.getPartitionInfoTableName()
		proc_partition_size = this.getObjectName(PROC_GET_PARTITION_SIZE)
		proc_current_partition = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		proc_create_partition = this.getObjectName(PROC_CREATE_PARTITION)
		proc_add_constraints = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)
		small_part_size = str(this.config[CFG_SMALL_PART_SIZE])

		header = \
			[
				this.getProcedureHeader(proc_name, [proc_partition_size, proc_current_partition, proc_create_partition]),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"AS",
				"	v_next_partition_nr_str         VARCHAR2(10);",
				"	v_current_partition_nr          NUMBER(10,0);",
				"	v_partition_size                NUMBER(19,0);",
				"	v_min_row_nr                    NUMBER(19,0);",
				"	v_max_row_nr                    NUMBER(19,0);",
				"	v_refresh_row_nr                NUMBER(19,0);",
				"	v_next_partition_nr             NUMBER(10,0);",
				"	v_row_count                     NUMBER(10,0);"
			]

		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			header.append("	v_min_" + exploded_id_col + "                   NUMBER(19,0);")
			header.append("	v_max_" + exploded_id_col + "                   NUMBER(19,0);")
		
		body = \
			[
				"BEGIN",
				"	-- Only continue if there are no partitions in a",
				"	-- pre-prepared (state=0) or in the process of being prepared (state = -1)",
				"	BEGIN",
				"		SELECT 1 INTO v_row_count FROM DUAL WHERE",
				"			EXISTS (SELECT * FROM " + info_table_name + " WHERE state IN (-1,0));",
				"	EXCEPTION",
				"		WHEN NO_DATA_FOUND THEN v_row_count := 0;",
				"	END;",
				"	IF (v_row_count = 1) THEN",
				"		RETURN;",
				"	END IF;",
				"",
				"	-- Read the size of a partition",
				"	" + proc_partition_size + "(v_partition_size);",
				"",
				"	-- Get the current partition number",
				"	" + proc_current_partition + "(v_current_partition_nr);",
				"",
				"	-- Calculate the next partition number and it's max and min row_nr",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		v_next_partition_nr := 1;",
				"		v_min_row_nr := 1;",
				"		v_max_row_nr := v_partition_size-1;",
				"	ELSE",
				"		v_next_partition_nr := v_current_partition_nr + 1;",
				"",
				"		BEGIN",
				"			SELECT",
				"				(max_row_nr + 1),",
				"				(max_row_nr + v_partition_size)",
				"			INTO",
				"				v_min_row_nr,",
				"				v_max_row_nr",
				"			FROM",
				"				" + info_table_name,
				"			WHERE",
				"				partition_nr = v_current_partition_nr;",
				"		EXCEPTION",
				"			WHEN NO_DATA_FOUND THEN",
				"				v_min_row_nr := NULL;",
				"				v_max_row_nr := NULL;",
				"		END;",
				"	END IF;",
				"",
				"	-- If the table size is greater than " + small_part_size + " rows,",
				"	--	the refresh will happen when the table reaches " + small_part_size + ".",
				"	-- Else refreshing of the current views will happen half way between switching",
				"	-- to a new table set.",
				"	IF (v_partition_size > " + small_part_size + ") THEN",
				"		v_refresh_row_nr := v_min_row_nr + " + small_part_size + ";",
				"	ELSE",
				"		v_refresh_row_nr := (v_max_row_nr + v_min_row_nr) / 2;",
				"	END IF;",
				""
			]
			
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			exploded_factor = str(this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR])
			exploded_factor_less1 = str(this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR]-1)
			body.append("	v_min_" + exploded_id_col + " := v_min_row_nr * " + exploded_factor + ";")
			body.append("	-- Multiplication factor -1 so that no gaps in ranges")
			body.append("	v_max_" + exploded_id_col + " := (v_max_row_nr * " + exploded_factor + ") + " + exploded_factor_less1 + ";")
			body.append("")
		
		body2 = \
			[
				"	v_next_partition_nr_str  := CAST(v_next_partition_nr AS VARCHAR2);",
				"",
				"	-- Create an entry in this table so that we don't have a problem with two threads creating the",
				"	-- tables at the same time (this will bomb if somebody else is also trying to insert an entry",
				"	-- with this partition_nr).",
				"	INSERT INTO	" + info_table_name + "(",
				"		partition_nr,",
				"		min_row_nr,",
				"		max_row_nr,",
				"		refresh_row_nr,",
				"		creation_date,",
				"		start_date,",
				"		end_date,",
				"		state)",
				"	VALUES(",
				"		v_next_partition_nr,",
				"		v_min_row_nr,",
				"		v_max_row_nr,",
				"		v_refresh_row_nr,",
				"		SYSTIMESTAMP,",
				"		NULL,",
				"		NULL,",
				"		-1);",
				"",
				"	-- Create the partition",
				"	" + proc_create_partition + "(",
				"		v_next_partition_nr_str"
			]
			
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body2[-1] = body2[-1] + ","
			body2.append("		v_min_" + exploded_id_col)
		body2[-1] = body2[-1] + ");"
			
		body3 = \
			[
				"",
				"	-- 'Create' the constraints. This actually adds the new partitions",
				"	" + proc_add_constraints + "(", 
				"		v_next_partition_nr_str,",
				"		v_min_row_nr,",
				"		v_max_row_nr"
			]
		
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body3[-1] = body3[-1] + ","
			body3.append("		v_min_" + exploded_id_col + ",")
			body3.append("		v_max_" + exploded_id_col)
		body3[-1] = body3[-1] + ");"
			
		trailer = \
			[
				"",
				"	-- Indicate that the tables have now been properly prepared.",
				"	UPDATE",
				"		" + info_table_name,
				"	SET",
				"		state = 0",
				"	WHERE",
				"		partition_nr = v_next_partition_nr;",
				"END;",
				this.getProcedureTrailer(proc_name),
				""
			]

		lines = TSQLParserTools.Coalesce((header, body, body2, body3, trailer))
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], lines)

	#---------------------------------------------------------------------------#
	def generateDB2SQLCreatePendingProc(this):
		proc_name = this.getObjectName(PROC_CREATE_PENDING)
		info_table_name = this.getPartitionInfoTableName()
		proc_partition_size = this.getObjectName(PROC_GET_PARTITION_SIZE)
		proc_current_partition = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		proc_create_partition = this.getObjectName(PROC_CREATE_PARTITION)
		proc_add_constraints = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)
		small_part_size = str(this.config[CFG_SMALL_PART_SIZE])

		exploded_locals = []
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			exploded_locals.append("	DECLARE v_min_" + exploded_id_col + " BIGINT;")
			exploded_locals.append("	DECLARE v_max_" + exploded_id_col + " BIGINT;")

		header = \
			[
				this.getProcedureHeader(proc_name, [proc_partition_size, proc_current_partition, proc_create_partition]),
				"CREATE PROCEDURE " + proc_name + "(",
				"	IN v_num_partitions INT,",
				"	OUT v_num_partitions_created INT)",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_existing_partitions INT;",
				"	DECLARE v_partitions_to_create INT;",
				"	DECLARE v_partition_size BIGINT;",
				"	DECLARE v_last_partition_nr INT;",
				"	DECLARE v_next_partition_nr INT;",
				"	DECLARE v_min_row_nr BIGINT;",
				"	DECLARE v_max_row_nr BIGINT;",
				"	DECLARE v_refresh_row_nr BIGINT;",
				"	DECLARE v_next_partition_nr_str VARCHAR(10);",
				exploded_locals,
				"",
				"	IF( v_num_partitions IS NULL ) THEN",
				"		SET v_num_partitions = 1;",
				"	END IF;",
				"",
				"	--",
				"	-- Only continue if there are no partitions in a state \'0\',",
				"	-- pre-prepared, or in the process of being prepared, state \'-1\'.",
				"	--",
				"	SELECT",
				"		COUNT(*)",
				"	INTO",
				"		v_existing_partitions",
				"	FROM",
				"		"+info_table_name,
				"	WHERE",
				"		(state IN (-1, 0));",
				"",
				"	IF (v_existing_partitions >= v_num_partitions) THEN",
				"		SET v_num_partitions_created = 0;",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	SET v_partitions_to_create = (v_num_partitions-v_existing_partitions);",
				"	SET v_num_partitions_created = v_partitions_to_create;",
				"",
				"	-- Read the size of a partition",
				"	CALL " + proc_partition_size + "(v_partition_size);",
				"",
				"	WHILE (v_partitions_to_create > 0)DO",
				"		-- Get the last partition id",
				"		SELECT",
				"			MAX(partition_nr)",
				"		INTO",
				"			v_last_partition_nr",
				"		FROM",
				"			"+info_table_name,
				"		WHERE",
				"			(state IN (-1, 0, 1));",
				"",
				"		-- Calculate the next partition number and it's max and min row_nr",
				"		IF (v_last_partition_nr IS NULL) THEN",
				"			SET v_next_partition_nr = 1;",
				"			SET v_min_row_nr = 1;",
				"			SET v_max_row_nr = v_partition_size-1;",
				"		ELSE",
				"			SET v_next_partition_nr = v_last_partition_nr + 1;",
				"",
				"			SELECT",
				"				(max_row_nr + 1),",
				"				(max_row_nr + v_partition_size)",
				"			INTO",
				"				v_min_row_nr,",
				"				v_max_row_nr",
				"			FROM",
				"				" + info_table_name,
				"			WHERE",
				"				partition_nr = v_last_partition_nr;",
				"		END IF;",
				"",
				"		-- If the table size is greater than " + small_part_size + " rows,",
				"		--	the refresh will happen when the table reaches " + small_part_size + ".",
				"		-- Else refreshing of the current views will happen half way between switching",
				"		-- to a new table set.",
				"		IF (v_partition_size > " + small_part_size + ") THEN",
				"			SET v_refresh_row_nr = v_min_row_nr + " + small_part_size + ";",
				"		ELSE",
				"			SET v_refresh_row_nr = (v_max_row_nr + v_min_row_nr) / 2;",
				"		END IF;",
				""
			]
			
		header = TSQLParserTools.Coalesce(header)
			
		body = []
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			exploded_factor = str(this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR])
			exploded_factor_less1 = str(this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR]-1)
			body.append("		SET v_min_" + exploded_id_col + " = (v_min_row_nr * " + exploded_factor + ");")
			body.append("		-- Multiplication factor -1 so that no gaps in ranges")
			body.append("		SET v_max_" + exploded_id_col + " = (v_max_row_nr * " + exploded_factor + ") + " + exploded_factor_less1 + ";")
			body.append("")
		
		body2 = \
			[
				"		SET v_next_partition_nr_str = RTRIM(CHAR(v_next_partition_nr));",
				"",
				"		-- Create an entry in this table so that we don't have a problem with two threads creating the",
				"		-- tables at the same time (this will bomb if somebody else is also trying to insert an entry",
				"		-- with this partition_nr).",
				"		INSERT INTO	" + info_table_name + "(",
				"			partition_nr,",
				"			min_row_nr,",
				"			max_row_nr,",
				"			refresh_row_nr,",
				"			creation_date,",
				"			start_date,",
				"			end_date,",
				"			state)",
				"		VALUES(",
				"			v_next_partition_nr,",
				"			v_min_row_nr,",
				"			v_max_row_nr,",
				"			v_refresh_row_nr,",
				"			CURRENT TIMESTAMP,",
				"			NULL,",
				"			NULL,",
				"			-1);",
				"",
				"		--",
				"		-- Invoke " + proc_create_partition + " to create the new partition.",
				"		--",
				"		CALL " + proc_create_partition + "(",
				"			v_next_partition_nr_str"
			]
			
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body2[-1] = body2[-1] + ","
			body2.append("			v_min_" + exploded_id_col)
		body2.append("			);")
			
		body3 = \
			[
				"",
				"		--",
				"		-- Create the table constraints used to ensure that the entries",
				"		-- conform to the identity value range.",
				"		--",
				"		CALL " + proc_add_constraints + "(", 
				"			v_next_partition_nr_str,",
				"			v_min_row_nr,",
				"			v_max_row_nr"
			]
		
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body3[-1] = body3[-1] + ","
			body3.append("			v_min_" + exploded_id_col + ",")
			body3.append("			v_max_" + exploded_id_col)
		body3.append("			);")
			
		trailer = \
			[
				"",
				"		--",
				"		-- Update the " + info_table_name + " table to indicate that the",
				"		-- partition has been successfully created.",
				"		--",
				"		UPDATE",
				"			" + info_table_name,
				"		SET",
				"			state = 0",
				"		WHERE",
				"			partition_nr = v_next_partition_nr;",
				"		SET v_partitions_to_create = (v_partitions_to_create-1);",
				"	END WHILE;",
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, body, body2, body3, trailer)))
		
	#---------------------------------------------------------------------------#
	def generateDB2400SQLCreatePendingProc(this):
		proc_name = this.getObjectName(PROC_CREATE_PENDING)
		info_table_name = this.getPartitionInfoTableName()
		proc_partition_size = this.getObjectName(PROC_GET_PARTITION_SIZE)
		proc_current_partition = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		proc_create_partition = this.getObjectName(PROC_CREATE_PARTITION)
		proc_add_constraints = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)
		small_part_size = str(this.config[CFG_SMALL_PART_SIZE])

		exploded_locals = []
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			exploded_locals.append("	DECLARE v_min_" + exploded_id_col + " BIGINT;")
			exploded_locals.append("	DECLARE v_max_" + exploded_id_col + " BIGINT;")

		header = \
			[
				this.getProcedureHeader(proc_name, [proc_partition_size, proc_current_partition, proc_create_partition]),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_partition_size BIGINT;",
				"	DECLARE v_current_partition_nr INT;",
				"	DECLARE v_next_partition_nr INT;",
				"	DECLARE v_next_partition_nr_str VARCHAR(10);",
				"	DECLARE v_min_row_nr BIGINT;",
				"	DECLARE v_max_row_nr BIGINT;",
				"	DECLARE v_refresh_row_nr BIGINT;",
				exploded_locals,
				"",
				"	--",
				"	-- Only continue if there are no partitions in a state \'0\',",
				"	-- pre-prepared, or in the process of being prepared, state \'-1\'.",
				"	--",
				"	IF (EXISTS (SELECT * FROM " + info_table_name + " WHERE state IN (-1,0))) THEN",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	CALL " + proc_partition_size + "(v_partition_size);",
				"",
				"	CALL " + proc_current_partition + "(v_current_partition_nr);",
				"",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		SET v_next_partition_nr = 1;",
				"		SET v_min_row_nr = 1;",
				"		SET v_max_row_nr = v_partition_size-1;",
				"	ELSE",
				"		SET v_next_partition_nr = v_current_partition_nr + 1;",
				"",
				"		SELECT",
				"			(max_row_nr + 1),",
				"			(max_row_nr + v_partition_size)",
				"		INTO",
				"			v_min_row_nr,",
				"			v_max_row_nr",
				"		FROM",
				"			" + info_table_name,
				"		WHERE",
				"			partition_nr = v_current_partition_nr;",
				"	END IF;",
				"",
				"	--",
				"	-- If the table size is greater than " + small_part_size + " rows,",
				"	--	the refresh will happen when the table reaches " + small_part_size + ".",
				"	-- Otherwise refreshing of the current views will happen half way",
				"	-- between switching to a new table set.",
				"	--",
				"	IF (v_partition_size > " + small_part_size + ") THEN",
				"		SET v_refresh_row_nr = v_min_row_nr + " + small_part_size + ";",
				"	ELSE",
				"		SET v_refresh_row_nr = (v_max_row_nr + v_min_row_nr) / 2;",
				"	END IF;",
				""
			]
			
		header = TSQLParserTools.Coalesce(header)
			
		body = []
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			exploded_factor = str(this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR])
			exploded_factor_less1 = str(this.config[CFG_TABLES][table_name][IDX_EXPLODED_FACTOR]-1)
			body.append("	SET v_min_" + exploded_id_col + " = (v_min_row_nr * " + exploded_factor + ");")
			body.append("	SET v_max_" + exploded_id_col + " = (v_max_row_nr * " + exploded_factor + ") + " + exploded_factor_less1 + ";")
			body.append("")
		
		body2 = \
			[
				"	SET v_next_partition_nr_str = RTRIM(CHAR(v_next_partition_nr));",
				"",
				"	--",
				"	-- Create an entry in this table so that we don't have a problem ",
				"	-- with two threads creating the tables at the same time.",
				"	--",
				"	INSERT INTO " + info_table_name,
				"	(",
				"		partition_nr,",
				"		min_row_nr,",
				"		max_row_nr,",
				"		refresh_row_nr,",
				"		creation_date,",
				"		start_date,",
				"		end_date,",
				"		state",
				"	)",
				"	VALUES",
				"	(",
				"		v_next_partition_nr,",
				"		v_min_row_nr,",
				"		v_max_row_nr,",
				"		v_refresh_row_nr,",
				"		CURRENT TIMESTAMP,",
				"		NULL,",
				"		NULL,",
				"		-1",
				"	);",
				"",
				"	--",
				"	-- Invoke " + proc_create_partition + " to create the new partition.",
				"	--",
				"	CALL " + proc_create_partition + "(",
				"		v_next_partition_nr_str"
			]
			
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body2[-1] = body2[-1] + ","
			body2.append("		v_min_" + exploded_id_col)
		body2.append("		);")
			
		body3 = \
			[
				"",
				"	--",
				"	-- Create the table constraints used to ensure that the entries",
				"	-- conform to the identity value range.",
				"	--",
				"	CALL " + proc_add_constraints + "(", 
				"		v_next_partition_nr_str,",
				"		v_min_row_nr,",
				"		v_max_row_nr"
			]
		
		for table_name in this.exploded_table_names:
			exploded_id_col = this.config[CFG_TABLES][table_name][IDX_EXPLODED_IDENTITY_COLUMN]
			body3[-1] = body3[-1] + ","
			body3.append("		v_min_" + exploded_id_col + ",")
			body3.append("		v_max_" + exploded_id_col)
		body3.append("		);")
			
		trailer = \
			[
				"",
				"	--",
				"	-- Update the " + info_table_name + " table to indicate that the",
				"	-- partition has been successfully created.",
				"	--",
				"	UPDATE",
				"		" + info_table_name,
				"	SET",
				"		state = 0",
				"	WHERE",
				"		partition_nr = v_next_partition_nr;",
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((header, body, body2, body3, trailer)))

	#===========================================================================#
	def generateSQLPreparePendingProc(this):
		proc_name = this.getObjectName(PROC_PREPARE_PENDING)
		proc_create_pending = this.getObjectName(PROC_CREATE_PENDING)
		proc_refresh_all_views = this.getObjectName(PROC_REFRESH_ALL_VIEWS)
		info_table_name = this.getPartitionInfoTableName()

		body = \
			[
				this.getProcedureHeader(proc_name, [proc_create_pending, proc_refresh_all_views]),
				"CREATE PROCEDURE " + proc_name,
				"	@num_partitions INT",
				"AS",
				"BEGIN",
				"	DECLARE @num_partitions_created INT",
				"",
				"	-- Create the pending partition.",
				"	EXEC " + proc_create_pending + " @num_partitions, @num_partitions_created OUTPUT",
				"",
				"	-- Return the pending partition information to the caller.",
				"	SELECT",
				"		partition_nr,",
				"		min_row_nr,",
				"		max_row_nr,",
				"		refresh_row_nr,",
				"		creation_date,",
				"		start_date,",
				"		end_date,",
				"		state",
				"	FROM",
				"		" + info_table_name,
				"	ORDER BY partition_nr ASC",
				"",
				"	IF (@num_partitions_created > 0)",
				"	BEGIN",
				"		-- Update the views",
				"		EXEC "+proc_refresh_all_views,
				"	END",
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], body)
		
	#===========================================================================#
	def generateTSQLActivatePendingProc(this):
		proc_name = this.getObjectName(PROC_ACTIVATE_PENDING)
		proc_get_pending = this.getObjectName(PROC_GET_PENDING_PARTITION)
		proc_refresh_identity_views = this.getObjectName(PROC_REFRESH_IDENTITY_CURRENT_VIEWS)
		proc_get_partition_info = this.getObjectName(PROC_GET_CURRENT_PARTITION_INFO)
		info_table_name = this.getPartitionInfoTableName()

		body = \
			[
				this.getProcedureHeader(proc_name, [proc_get_pending, proc_refresh_identity_views]),
				"CREATE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	-- Get the next partition number",
				"	DECLARE @next_partition_nr INT",
				"	SELECT @next_partition_nr = NULL",
				"	EXEC " + proc_get_pending + " @next_partition_nr OUTPUT",
				"",
				"	-- Check that we do have a table to switch to.",
				"	IF (@next_partition_nr IS NULL)",
				"	BEGIN",
				"		RETURN",
				"	END",
				"",
				"	-- Mark the current table as simply \"active\".",
				"	UPDATE",
				"		" + info_table_name,
				"	SET",
				"		state = 2,					-- Active, but not current",
				"		end_date = GETDATE()",
				"	WHERE",
				"		state = 1						-- Current",
				"",
				"	-- Activate the next table and mark it as the \"current\"",
				"	UPDATE",
				"		" + info_table_name,
				"	SET",
				"		start_date = GETDATE(),",
				"		state = 1						-- Current.",
				"	WHERE",
				"		partition_nr = @next_partition_nr",
				"",
				"	-- Note that at this point the current views do not need to be updated",
				"	-- because they contain both the previously active table and the newly",
				"	-- activated table. As a performance optimisation the current views are",
				"	-- only updated later by an explicit call from the calling Java code.",
				"	-- (Only the views onto tables with identity columns need to be updated",
				"	-- because it does not span multiple tables)",
				"	EXEC " + proc_refresh_identity_views + " @next_partition_nr",
				"",
				"	-- Invoke the get_partition_info stored procedure to return the",
				"	-- details on the partition which has just been activated.",
				"	EXEC " + proc_get_partition_info,
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
	
	#===========================================================================#
	def generatePLSQLActivatePendingProc(this):
		proc_name = this.getObjectName(PROC_ACTIVATE_PENDING)
		proc_get_pending = this.getObjectName(PROC_GET_PENDING_PARTITION)
		proc_refresh_identity_views = this.getObjectName(PROC_REFRESH_IDENTITY_CURRENT_VIEWS)
		proc_get_partition_info = this.getObjectName(PROC_GET_CURRENT_PARTITION_INFO)
		info_table_name = this.getPartitionInfoTableName()

		body = \
			[
				this.getProcedureHeader(proc_name, [proc_get_pending, proc_refresh_identity_views]),
				#TODO: STUB to be completed
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)
	
	#===========================================================================#
	def generateDB2SQLActivatePendingProc(this):
		proc_name = this.getObjectName(PROC_ACTIVATE_PENDING)
		proc_get_pending = this.getObjectName(PROC_GET_PENDING_PARTITION)
		proc_refresh_identity_views = this.getObjectName(PROC_REFRESH_IDENTITY_CURRENT_VIEWS)
		proc_get_partition_info = this.getObjectName(PROC_GET_CURRENT_PARTITION_INFO)
		info_table_name = this.getPartitionInfoTableName()

		dependencies = [proc_get_pending, proc_refresh_identity_views]
		(hook_lines, hook_dependencies) = this.generateDB2SQLActivatePendingProcHook(0)
		dependencies = dependencies + hook_dependencies
		
		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"DYNAMIC RESULT SETS 1",
				"CALLED ON NULL INPUT",
				"BEGIN",
				"	DECLARE v_next_partition_nr            INTEGER;",
				"	SET v_next_partition_nr = NULL;",
				"	-- Get the next partition number",
				"	CALL " + proc_get_pending + "(v_next_partition_nr);",
				"",
				"	-- Check that we do have a table to switch to.",
				"	IF (v_next_partition_nr IS NULL) THEN",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	-- Mark the current table as simply active.",
				"	UPDATE",
				"		" + info_table_name,
				"	SET",
				"		state = 2,",
				"		end_date = CURRENT TIMESTAMP",
				"	WHERE",
				"		(state = 1);",
				"",
				"	-- Activate the next table and mark it as the current",
				"	UPDATE",
				"		" + info_table_name,
				"	SET",
				"		start_date = CURRENT TIMESTAMP,",
				"		state = 1",
				"	WHERE",
				"		(partition_nr = v_next_partition_nr);",
				"",
				"	-- Note that at this point the current views do not need to be updated",
				"	-- because they contain both the previously active table and the newly",
				"	-- activated table. As a performance optimisation the current views are",
				"	-- only updated later by an explicit call from the calling Java code.",
				"	-- (Only the views onto tables with identity columns need to be updated",
				"	-- because it does not span multiple tables)",
				"	CALL " + proc_refresh_identity_views + "(v_next_partition_nr);",
				"",
			]

		for line in hook_lines:
			body.append(line)

		trailer = \
		[
			"	-- Invoke the get_partition_info stored procedure to return the",
			"	-- details on the partition which has just been activated.",
			"	CALL " + proc_get_partition_info + ";",
			"END",
			"",
			this.getProcedureTrailer(proc_name),
			"",
		]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], TSQLParserTools.Coalesce((body, trailer)))

	#===========================================================================#
	def generateDB2400SQLActivatePendingProc(this):
		proc_name = this.getObjectName(PROC_ACTIVATE_PENDING)
		proc_get_pending = this.getObjectName(PROC_GET_PENDING_PARTITION)
		proc_refresh_identity_views = this.getObjectName(PROC_REFRESH_IDENTITY_CURRENT_VIEWS)
		proc_get_partition_info = this.getObjectName(PROC_GET_CURRENT_PARTITION_INFO)
		info_table_name = this.getPartitionInfoTableName()

		body = \
			[
				this.getProcedureHeader(proc_name, [proc_get_pending, proc_refresh_identity_views]),
				#TODO: STUB to be completed
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

	#===========================================================================#
	# Generates procs for dropping some or all of the tables/partitions.
	def generateDestructionProcs(this):
		this.generateTSQLDropPartitionProc()
		this.generatePLSQLDropPartitionProc()
		this.generateDB2SQLDropPartitionProc()
		this.generateDB2400SQLDropPartitionProc()

		this.generateSQLDropExpiredTablesProc()
		this.generateSQLDropMarkedTablesProc()
		this.generateSQLDropAgedTablesProc()
		
	#===========================================================================#
	def generateTSQLDropPartitionProc(this):
		proc_name = this.getObjectName(PROC_DROP_PARTITION)

		header = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name,
				"	@partition_nr 		VARCHAR(10)",
				"AS",
				"BEGIN"
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], header)
		
		this.writeFile(
			this.config[CFG_TSQL_PROC_OUTPUT_FILE], 
			this.generateTSQLDropPartitionProcHook(0))
		
		for table_name in this.config[CFG_TABLES].keys():
			body = \
				[
					"	IF (@partition_nr = '0')",
					"	BEGIN",
					"		IF EXISTS (SELECT * FROM sysobjects WHERE name = '" + table_name + "_0' AND type = 'V')",
					"			EXEC ('DROP VIEW " + table_name + "')",
					"		IF EXISTS (SELECT * FROM sysobjects WHERE name = '" + table_name + "_0_old' AND type = 'U')",
					"			EXEC ('DROP TABLE " + table_name + "_old')",
					"	END",
					"	ELSE",
					"	BEGIN",
					"		EXEC ('DROP TABLE " + table_name + "_' + @partition_nr)",
					"	END",
					""
				]				
			this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

		this.writeFile(
			this.config[CFG_TSQL_PROC_OUTPUT_FILE], 
			this.generateTSQLDropPartitionProcHook(1))

		trailer = \
			[
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], trailer)

	#---------------------------------------------------------------------------#
	def generatePLSQLDropPartitionProc(this):
		proc_name = this.getObjectName(PROC_DROP_PARTITION)

		header = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"	(v_partition_nr VARCHAR2)",
				"AS",
				"	v_row_count NUMBER(10,0);",
				"BEGIN"
			]

		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], header)
		
		this.writeFile(
			this.config[CFG_TSQL_PROC_OUTPUT_FILE], 
			this.generatePLSQLDropPartitionProcHook(0))
		
		for table_name in this.config[CFG_TABLES].keys():
			o_table_name = string.upper(table_name)
			body = \
				[
					"	IF (v_partition_nr = '0') THEN",
					"		BEGIN",
					"			SELECT 1 INTO v_row_count FROM DUAL WHERE EXISTS(SELECT * FROM USER_VIEWS WHERE VIEW_NAME = '" + o_table_name + "_0');",
					"		EXCEPTION",
					"			WHEN NO_DATA_FOUND THEN v_row_count := 0;",
					"		END;",
					"		IF (v_row_count = 1) THEN",
					"			EXECUTE IMMEDIATE ('DROP VIEW " + o_table_name + "_0');",
					"		END IF;",
					"		BEGIN",
					"			SELECT 1 INTO v_row_count FROM DUAL WHERE EXISTS(SELECT * FROM USER_VIEWS WHERE VIEW_NAME = '" + o_table_name + "_0_old');",
					"		EXCEPTION",
					"			WHEN NO_DATA_FOUND THEN v_row_count := 0;",
					"		END;",
					"		IF (v_row_count = 1) THEN",
					"			EXECUTE IMMEDIATE ('DROP TABLE " + o_table_name + "_0_old');",
					"		END IF;",
					"	ELSE",
					"		EXECUTE IMMEDIATE ('ALTER TABLE " + o_table_name + " DROP PARTITION " + o_table_name + "_' || v_partition_nr);",
					"	END IF;",
					""
				]
			this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)

		this.writeFile(
			this.config[CFG_TSQL_PROC_OUTPUT_FILE], 
			this.generatePLSQLDropPartitionProcHook(1))

		trailer = \
			[
				"END;",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], trailer)

	#---------------------------------------------------------------------------#
	def generateDB2SQLDropPartitionProc(this):
		proc_name = this.getObjectName(PROC_DROP_PARTITION)

		header = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name + "(",
				"	v_partition_nr 		VARCHAR(10)",
				")",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_stmt VARCHAR(256);"
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], header)
		
		this.writeFile(
			this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], 
			this.generateDB2SQLDropPartitionProcHook(0))
		
		for table_name in this.config[CFG_TABLES].keys():
		
			table_name_upper = string.upper(table_name)
		
			body = \
				[
					"",
					"	IF (PDF_TABLE_EXISTS(CURRENT SCHEMA, '" + table_name_upper + "_' || v_partition_nr) = 1) THEN",
					"		SET v_stmt = 'DROP TABLE " + table_name + "_' || v_partition_nr;",
					"		EXECUTE IMMEDIATE v_stmt;",
					"	END IF;",
				]				
			this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		this.writeFile(
			this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], 
			this.generateDB2SQLDropPartitionProcHook(1))

		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], trailer)
		
	#---------------------------------------------------------------------------#
	def generateDB2400SQLDropPartitionProc(this):
		proc_name = this.getObjectName(PROC_DROP_PARTITION)

		header = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE PROCEDURE " + proc_name + "(",
				"	v_partition_nr 		VARCHAR(10)",
				")",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_stmt VARCHAR(256);"
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], header)
		
		this.writeFile(
			this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], 
			this.generateDB2400SQLDropPartitionProcHook(0))
		
		for table_name in this.config[CFG_TABLES].keys():
		
			upper_table_name = string.upper(table_name)
		
			body = \
				[
					"",
					"	IF EXISTS (SELECT * FROM QSYS2.SYSTABLES WHERE TABLE_SCHEMA = CURRENT SCHEMA AND TABLE_NAME = '" + upper_table_name + "_' || v_partition_nr) THEN",
					"		SET v_stmt = 'DROP TABLE " + table_name + "_' || v_partition_nr;",
					"		EXECUTE IMMEDIATE v_stmt;",
					"	END IF;",
				]				
			this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
			
		this.writeFile(
			this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], 
			this.generateDB2400SQLDropPartitionProcHook(1))

		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], trailer)		
		
	#===========================================================================#
	def generateSQLDropExpiredTablesProc(this):
		proc_name = this.getObjectName(PROC_DROP_EXPIRED_TABLES)
		info_table_name = this.getPartitionInfoTableName()
		proc_refresh_global_views = this.getObjectName(PROC_REFRESH_GLOBAL_VIEWS)
		proc_drop_marked = this.getObjectName(PROC_DROP_MARKED_TABLES)

		body = \
			[
				this.getProcedureHeader(proc_name, [proc_drop_marked, proc_refresh_global_views]),
				"CREATE PROCEDURE " + proc_name,
				"	@expired_date DATETIME",
				"AS",
				"BEGIN",
				"	--",
				"	-- Mark expired tables as expired (except the currently active ",
				"	-- table, that will never need to be updated).",
				"	--",
				"	UPDATE",
				"		" + info_table_name, 
				"	SET",
				"		state = 3						-- To be deleted.",
				"	WHERE",
				"		state = 2 AND					-- The table is currently \"active\" (but not \"current\")",
				"		end_date < @expired_date	-- This table has now expired.",
				"",
				"	--",
				"	-- Save the number of tables that will now be deleted.",
				"	--",
				"	DECLARE @nr_deleted_tables INT",
				"	SELECT @nr_deleted_tables = @@ROWCOUNT",
				"",
				"	--",
				"	-- If there are no tables to be dropped then return.",
				"	--",
				"	IF (@nr_deleted_tables = 0)",
				"	BEGIN",
				"		RETURN",
				"	END",
				"",
				"	--",
				"	-- Gather information to report to the user.",
				"	--",
				"	DECLARE @oldest_deleted_start_date DATETIME",
				"	DECLARE @latest_deleted_end_date DATETIME",
				"	SELECT",
				"		@oldest_deleted_start_date = MIN(start_date),",
				"		@latest_deleted_end_date = MAX(end_date)",
				"	FROM",
				"		" + info_table_name,
				"	WHERE",
				"		state = 3						-- To be deleted.",
				"",
				"	--",
				"	-- Refresh the global views to ensure that these tables are no longer ",
				"	-- included in any of the stored procedures used by any applications.",
				"	-- This prevents the tables from being deleted from under the application.",
				"	--",
				"	EXEC " + proc_refresh_global_views,
				"",
				"	--",
				"	-- Drop marked tables.",
				"	--",
				"	EXEC " + proc_drop_marked,
				"",
				"	--",
				"	-- Report the results of the clean to the caller",
				"	--",
				"	SELECT",
				"		@nr_deleted_tables,",
				"		@expired_date,",
				"		@oldest_deleted_start_date,",
				"		@latest_deleted_end_date",
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], body)

	#===========================================================================#
	def generateSQLDropMarkedTablesProc(this):
		proc_name = this.getObjectName(PROC_DROP_MARKED_TABLES)
		info_table_name = this.getPartitionInfoTableName()
		proc_refresh_all = this.getObjectName(PROC_REFRESH_ALL_VIEWS)
		proc_drop_partition = this.getObjectName(PROC_DROP_PARTITION)

		body = \
			[
				this.getProcedureHeader(proc_name, [proc_refresh_all, proc_drop_partition]),
				"CREATE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	--",
				"	-- Refresh the views.",
				"	--",
				"	EXEC " + proc_refresh_all,
				"",
				"	--",
				"	-- Now drop the expired tables.",
				"	--",
				"	DECLARE expd_tbls_cursor CURSOR LOCAL FOR",
				"		SELECT ",
				"			partition_nr",
				"		FROM",
				"			" + info_table_name,
				"		WHERE",
				"			state = 3 OR state = 4			-- To be deleted.",
				"	OPEN expd_tbls_cursor",
				"",
				"	DECLARE @partition_nr			INTEGER",
				"	DECLARE @expired_partition_nr VARCHAR(10)",
				"",
				"	FETCH NEXT FROM expd_tbls_cursor INTO @partition_nr",
				"	WHILE (@@FETCH_STATUS = 0)",
				"	BEGIN",
				"		SET @expired_partition_nr = CONVERT(VARCHAR(10), @partition_nr)",
				"		EXEC " + proc_drop_partition + " @expired_partition_nr",
				"",
				"		DELETE FROM " + info_table_name + " WHERE CURRENT OF expd_tbls_cursor",
				"",
				"		FETCH NEXT FROM expd_tbls_cursor INTO @partition_nr",
				"	END",
				"",
				"	CLOSE expd_tbls_cursor",
				"	DEALLOCATE expd_tbls_cursor",
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], body)
		
	#===========================================================================#
	def generateSQLDropAgedTablesProc(this):
		proc_name = this.getObjectName(PROC_DROP_AGED_TABLES)
		proc_drop_expired = this.getObjectName(PROC_DROP_EXPIRED_TABLES)
		
		body = this.getSQLAgedTableProcDefn(proc_name, proc_drop_expired)
		
		if (body is None):
			return

		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], body)
		
	#===========================================================================#
	def generateRefreshViewsProcs(this):
		this.generateTSQLRefreshGlobalViewsProc()
		this.generateTSQLRefreshStdCurrentViewsProc()
		this.generateTSQLRefreshIdentityCurrentViewsProc()
		
		this.generatePLSQLRefreshGlobalViewsProc()
		this.generatePLSQLRefreshStdCurrentViewsProc()
		this.generatePLSQLRefreshIdentityCurrentViewsProc()

		this.generateDB2SQLRefreshGlobalViewsProc()
		this.generateDB2SQLRefreshStdCurrentViewsProc()
		this.generateDB2SQLRefreshIdentityCurrentViewsProc()
		
		this.generateDB2400SQLRefreshGlobalViewsProc()
		this.generateDB2400SQLRefreshStdCurrentViewsProc()
		this.generateDB2400SQLRefreshIdentityCurrentViewsProc()

		this.generateSQLRefreshAllViewsProc()

	#===========================================================================#
	def generateTSQLRefreshGlobalViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_GLOBAL_VIEWS)
		info_table_name = this.getPartitionInfoTableName()
		get_partition_proc = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		get_pending_partition_proc = this.getObjectName(PROC_GET_PENDING_PARTITION)

		dependencies = \
			[
				get_partition_proc,
				get_pending_partition_proc
			]

		for table_name in this.config[CFG_TABLES].keys():
			dependencies = dependencies + this.generateTSQLRefreshGlobalViewsProcHook(0, this.template_tables[table_name])

		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	DECLARE @current_partition_nr INT",
				"	DECLARE @pending_partition_nr INT",
				"",
				"	EXEC " + get_partition_proc + " @current_partition_nr OUTPUT",
				"	IF (@current_partition_nr IS NULL)",
				"	BEGIN",
				"		RETURN",
				"	END",
				"",
				"	DECLARE @current_partition_nr_str VARCHAR(10)",
				"	SELECT @current_partition_nr_str = CONVERT(VARCHAR(10),@current_partition_nr)",
				"",
				"	EXEC " + get_pending_partition_proc + " @pending_partition_nr OUTPUT",
				"	IF (@pending_partition_nr IS NULL)",
				"	BEGIN",
				"		SET @pending_partition_nr = 1",
				"	END",
				"",
				"	DECLARE @pending_partition_nr_str VARCHAR(10)",
				"	SELECT @pending_partition_nr_str = CONVERT(VARCHAR(10), @pending_partition_nr)",
				"",
			]
			
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], header)
		
		#
		# Declare and initialize string variables for the view definitions
		#
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	DECLARE @new_" + table_name + "_view_def VARCHAR(8000)")
			body.append("	SELECT @new_" + table_name + "_view_def =")
			body.append("		'ALTER VIEW " + table_name + " AS SELECT * FROM " + table_name + "_'+ @current_partition_nr_str")
			for line in this.generateTSQLRefreshGlobalViewsProcHook(1, this.template_tables[table_name]):
				body.append(line)
			body.append("")

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
			
		body = \
			[
				"	DECLARE active_tbl_cursor CURSOR LOCAL FOR",
				"		SELECT",
				"			CONVERT(VARCHAR(10),partition_nr)",
				"		FROM",
				"			" + info_table_name,
				"		WHERE",
				"			(state = 2)	OR 	-- \"Active\" table (excl. current which is already included)",
				"			(state = 0) 		-- \"Pending\" tables, which aren't yet active.",
				"		ORDER BY partition_nr DESC",
				"",
				"	OPEN active_tbl_cursor",
				"",
				"	DECLARE @partition_nr VARCHAR(10)",
				"",
				"	FETCH NEXT FROM active_tbl_cursor INTO @partition_nr",
				"",
				"	-- Note that we're building the view up in the reverse order.  The current table will be first,",
				"	-- followed by the \"new\" table and then the active tables (most recent first).",
				"	WHILE(@@FETCH_STATUS = 0)",
				"	BEGIN"
			]
		
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			body.append("		SELECT @new_" + table_name + "_view_def = @new_" + table_name + "_view_def +")
			body.append("			' UNION ALL SELECT * FROM " + table_name + "_' + @partition_nr")
			for line in this.generateTSQLRefreshGlobalViewsProcHook(2, this.template_tables[table_name]):
				body.append(line)
			body.append("")
		
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		body = \
			[
				"		FETCH NEXT FROM active_tbl_cursor INTO @partition_nr",
				"	END",
				"",
				"	CLOSE active_tbl_cursor",
				"	DEALLOCATE active_tbl_cursor",
				""
			]
			
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	EXEC(@new_" + table_name + "_view_def)")
			for line in this.generateTSQLRefreshGlobalViewsProcHook(3, this.template_tables[table_name]):
				body.append(line)

			table = this.template_tables[table_name]
			
			for privilege in table.getPrivileges():
				
				body += \
					[
						"	EXEC('" + this.removeObjectMarkup(privilege.toTSQLString().split("\n"))[0] + "')",
						""
					]
			
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		trailer = \
			[
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], trailer)

	#---------------------------------------------------------------------------#
	def generatePLSQLRefreshGlobalViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_GLOBAL_VIEWS)

		body = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	--",
				"	-- This is an empty proc. Because we're using Oracle's partitioned tables",
				"	-- there is no notion of 'global' views. The partitioned table fulfills that function. ",
				"	-- This proc is here for consistency.",
				"	--",
				"",
				"	NULL;",
				"END;",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)

	#---------------------------------------------------------------------------#
	def generateDB2SQLRefreshGlobalViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_GLOBAL_VIEWS)
		info_table_name = this.getPartitionInfoTableName()
		get_partition_proc = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		get_pending_partition_proc = this.getObjectName(PROC_GET_PENDING_PARTITION)

		dependencies = \
			[
				get_partition_proc,
				get_pending_partition_proc
			]

		table_view_locals = []
		for table_name in this.config[CFG_TABLES].keys():
			var_name = this.getObjectName("v_new_<<TABLE>>_vdef", table_name)
			table_view_locals.append("	DECLARE " + var_name + " VARCHAR(32672);")
			dependencies = dependencies + this.generateDB2SQLRefreshGlobalViewsProcHook(0, this.template_tables[table_name])

		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE SQLCODE INT DEFAULT 0;",
				"	DECLARE vg_fetch_status INT;",
				"	DECLARE v_stmt VARCHAR(200);",
				"	DECLARE v_partition_nr VARCHAR(10);",
				"	DECLARE v_current_partition_nr INT;",
				"	DECLARE v_current_partition_nr_str VARCHAR(10);",
				"	DECLARE v_pending_partition_nr INT;",				
				"	DECLARE v_new_present_proc_name VARCHAR(30);",
				"	DECLARE v_new_present_proc_def VARCHAR(32672);",
				"",
				table_view_locals,
				"",
				"	DECLARE active_tbl_cursor CURSOR FOR",
				"		SELECT",
				"			RTRIM(CHAR(partition_nr))",
				"		FROM",
				"			" + info_table_name,
				"		WHERE",
				"			state = 2 OR ",
				"			state = 0",
				"		ORDER BY partition_nr DESC;",
				"",
				"	CALL " + get_partition_proc + "(v_current_partition_nr);",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	SET v_current_partition_nr_str = RTRIM(CHAR(v_current_partition_nr));",
				"",
				"	CALL " + get_pending_partition_proc + "(v_pending_partition_nr);",
				"	IF (v_pending_partition_nr IS NULL) THEN",
				"		SET v_pending_partition_nr = 1;",
				"	END IF;",
				"",
			]
		
		header = TSQLParserTools.Coalesce(header)
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], header)
		
		#
		# Declare and initialize string variables for the view definitions
		#
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			upper_table_name = string.upper(table_name)
			var_name = this.getObjectName("v_new_<<TABLE>>_vdef", table_name)
			body.append("	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "') = 1) THEN ")
			body.append("		SET v_stmt = 'DROP VIEW " + table_name + "';")
			body.append("		EXECUTE IMMEDIATE v_stmt;")			
			body.append("	END IF;")
			body.append("")
			body.append("	SET " + var_name + " =")
			body.append("		'CREATE VIEW " + table_name + " AS SELECT * FROM " + table_name + "_' || v_current_partition_nr_str;")
						
			for line in this.generateDB2SQLRefreshGlobalViewsProcHook(1, this.template_tables[table_name]):
				body.append(line)
			body.append("")

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
			
		body = \
			[
				"	OPEN active_tbl_cursor;",
				"",
				"	FETCH FROM active_tbl_cursor INTO v_partition_nr;",
				"	SET vg_fetch_status = SQLCODE;",
				"",
				"	-- Note that we're building the view up in the reverse order.  The current table will be first,",
				"	-- followed by the \"new\" table and then the active tables (most recent first).",
				"	WHILE (vg_fetch_status = 0) DO",
			]
		
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			var_name = this.getObjectName("v_new_<<TABLE>>_vdef", table_name)
			body.append("		SET " + var_name + " = " + var_name + " ||")
			body.append("			' UNION ALL SELECT * FROM " + table_name + "_' || v_partition_nr;")
			for line in this.generateDB2SQLRefreshGlobalViewsProcHook(2, this.template_tables[table_name]):
				body.append(line)
			body.append("")
		
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		body = \
			[
				"		FETCH FROM active_tbl_cursor INTO v_partition_nr;",
				"		SET vg_fetch_status = SQLCODE;",
				"	END WHILE;",
				""
			]
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			table = this.template_tables[table_name]
			
			body.append("	EXECUTE IMMEDIATE " + this.getObjectName("v_new_<<TABLE>>_vdef", table_name) + ";")
			
			body.append("")
			
			for privilege in table.getPrivileges():
				body.append("	SET v_stmt = '"+this.removeObjectMarkup(privilege.toDB2SQLString().split("\n"))[0]+"';")
				body.append("	EXECUTE IMMEDIATE v_stmt;")
			
			body.append("")			
					
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			for line in this.generateDB2SQLRefreshGlobalViewsProcHook(3, this.template_tables[table_name]):
				body.append(line)

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], trailer)
		
	#---------------------------------------------------------------------------#
	def generateDB2400SQLRefreshGlobalViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_GLOBAL_VIEWS)
		info_table_name = this.getPartitionInfoTableName()
		get_partition_proc = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		get_pending_partition_proc = this.getObjectName(PROC_GET_PENDING_PARTITION)

		dependencies = \
			[
				get_partition_proc,
				get_pending_partition_proc
			]

		table_view_locals = []
		for table_name in this.config[CFG_TABLES].keys():
			var_name = this.getObjectName("v_new_<<TABLE>>_vdef", table_name)
			table_view_locals.append("	DECLARE " + var_name + " VARCHAR(32672);")
			dependencies = dependencies + this.generateDB2400SQLRefreshGlobalViewsProcHook(0, this.template_tables[table_name])

		header = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE SQLCODE INT DEFAULT 0;",
				"	DECLARE vg_fetch_status INT;",
				"	DECLARE v_stmt VARCHAR(200);",
				"	DECLARE v_partition_nr VARCHAR(10);",
				"	DECLARE v_current_partition_nr INT;",
				"	DECLARE v_current_partition_nr_str VARCHAR(10);",
				"	DECLARE v_pending_partition_nr INT;",				
				"	DECLARE v_pending_partition_nr_str VARCHAR(10);",
				"	DECLARE v_new_present_proc_name VARCHAR(30);",
				"	DECLARE v_new_present_proc_def VARCHAR(32672);",
				"",
				table_view_locals,
				"",
				"	DECLARE active_tbl_cursor CURSOR FOR",
				"		SELECT",
				"			RTRIM(CHAR(partition_nr))",
				"		FROM",
				"			" + info_table_name,
				"		WHERE",
				"			state = 2 OR ",
				"			state = 0",
				"		ORDER BY partition_nr DESC;",
				"",
				"	CALL " + get_partition_proc + "(v_current_partition_nr);",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	SET v_current_partition_nr_str = RTRIM(CHAR(v_current_partition_nr));",
				"",
				"	CALL " + get_pending_partition_proc + "(v_pending_partition_nr);",
				"	IF (v_pending_partition_nr IS NULL) THEN",
				"		SET v_pending_partition_nr = 1;",
				"	END IF;",
				"",
				"	SET v_pending_partition_nr_str = RTRIM(CHAR(v_pending_partition_nr));",
				"",
			]
		
		header = TSQLParserTools.Coalesce(header)
			
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], header)
		
		#
		# Declare and initialize string variables for the view definitions
		#
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			upper_table_name = string.upper(table_name)
			var_name = this.getObjectName("v_new_<<TABLE>>_vdef", table_name)
			body.append("	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "') = 1) THEN ")
			body.append("		SET v_stmt = 'DROP VIEW " + table_name + "';")
			body.append("		EXECUTE IMMEDIATE v_stmt;")			
			body.append("	END IF;")
			body.append("")
			body.append("	SET " + var_name + " =")
			body.append("		'CREATE VIEW " + table_name + " AS SELECT * FROM " + table_name + "_' || v_current_partition_nr_str;")
			for line in this.generateDB2400SQLRefreshGlobalViewsProcHook(1, this.template_tables[table_name]):
				body.append(line)
			body.append("")

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
			
		body = \
			[
				"	OPEN active_tbl_cursor;",
				"",
				"	FETCH FROM active_tbl_cursor INTO v_partition_nr;",
				"	SET vg_fetch_status = SQLCODE;",
				"",
				"	WHILE (vg_fetch_status = 0) DO",
			]
		
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			var_name = this.getObjectName("v_new_<<TABLE>>_vdef", table_name)
			body.append("		SET " + var_name + " = " + var_name + " || ")
			body.append("			' UNION ALL SELECT * FROM " + table_name + "_' || v_partition_nr;")
			for line in this.generateDB2400SQLRefreshGlobalViewsProcHook(2, this.template_tables[table_name]):
				body.append(line)
			body.append("")
		
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		body = \
			[
				"		FETCH FROM active_tbl_cursor INTO v_partition_nr;",
				"		SET vg_fetch_status = SQLCODE;",
				"	END WHILE;",
				""
			]
			
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			table = this.template_tables[table_name]
			
			body.append("	EXECUTE IMMEDIATE " + this.getObjectName("v_new_<<TABLE>>_vdef", table_name) + ";")
			
			body.append("")
			
			for privilege in table.getPrivileges():
				body.append("	SET v_stmt = '"+this.removeObjectMarkup(privilege.toDB2SQLString().split("\n"))[0]+"';")
				body.append("	EXECUTE IMMEDIATE v_stmt;")
			
			body.append("")			
					
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			for line in this.generateDB2400SQLRefreshGlobalViewsProcHook(3, this.template_tables[table_name]):
				body.append(line)

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		trailer = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], trailer)

	#===========================================================================#
	def generateTSQLRefreshStdCurrentViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_STD_CURRENT_VIEWS)
		get_partition_proc = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		get_pending_proc = this.getObjectName(PROC_GET_PENDING_PARTITION)
		info_table_name = this.getPartitionInfoTableName()
		
		body = \
			[
				this.getProcedureHeader(proc_name, [get_partition_proc, get_pending_proc]),
				"CREATE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	DECLARE @current_partition_nr INT",
				"	EXEC " + get_partition_proc + " @current_partition_nr OUTPUT",
				"	IF (@current_partition_nr IS NULL)",
				"	BEGIN",
				"		RETURN",
				"	END",
				"",
				"	DECLARE @current_partition_nr_str VARCHAR(10)",
				"	SELECT @current_partition_nr_str = CONVERT(VARCHAR(10),@current_partition_nr)",
				"",
			]
		
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.standard_table_names:
			body.append("	DECLARE @new_" + table_name + "_view_def VARCHAR(8000)")
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.standard_table_names:
			body.append("	SELECT @new_" + table_name + "_view_def = 'ALTER VIEW "+
				table_name+"_current AS SELECT * FROM "+table_name+"_'+@current_partition_nr_str")
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		body = \
			[
				"",
				"	DECLARE active_tables_cursor CURSOR FOR",
				"		SELECT",
				"			CONVERT(VARCHAR(10),partition_nr)",
				"		FROM",
				"			"+info_table_name,
				"		WHERE",
				"			(state = 0) 		-- 'new' tables, which aren't yet active.",
				"		ORDER BY partition_nr ASC",
				"	OPEN active_tables_cursor",
				"",
				"	DECLARE @partition_nr VARCHAR(10)",
				"",
				"	FETCH NEXT FROM active_tables_cursor INTO @partition_nr",
				"",
				"	-- Note that we're building the view up in the reverse order.  The current table will be first,",
				"	-- followed by the 'new' tables",
				"	WHILE @@FETCH_STATUS = 0",
				"	BEGIN",
			]
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

		body = []
		for table_name in this.standard_table_names:
			body.append("		SELECT @new_" + table_name + "_view_def = @new_" + table_name + "_view_def + ' UNION ALL SELECT * FROM "+
				table_name+"_'+@partition_nr")
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		body = \
			[
				"		FETCH NEXT FROM active_tables_cursor INTO @partition_nr",
				"	END",
				"",
				"	CLOSE active_tables_cursor",
				"	DEALLOCATE active_tables_cursor",
				"",
			]
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
			
		body = []
		for table_name in this.standard_table_names:
			body.append("	EXEC(@new_" + table_name + "_view_def)")
			
			table = this.template_tables[table_name]
			
			for privilege in table.getPrivileges():
				
				grant_stmt = this.removeObjectMarkup(privilege.toTSQLString().split("\n"))[0]
				grant_stmt = grant_stmt.replace(table_name, table_name + "_current")
				
				body += \
					[
						"	EXEC('" + grant_stmt + "')",
						""
					]
					
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]
			
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

	#---------------------------------------------------------------------------#
	def generatePLSQLRefreshStdCurrentViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_STD_CURRENT_VIEWS)

		body = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"AS",
				"   v_stmt VARCHAR2(32672);",
				"BEGIN",
				"	--",
				"	-- Although we're using Oracle's partitioned tables, ",
				"	-- we must re-create the synonyms which are marked invalid after",
				"	-- the reset.",
				"	--",
				"",
				"   v_stmt := 'CREATE OR REPLACE SYNONYM TM_TRANS_RET_CURRENT FOR TM_TRANS_RET';",
				"   EXECUTE IMMEDIATE v_stmt;",
				"",			
				"   v_stmt := 'CREATE OR REPLACE SYNONYM TM_TRANS_CURRENT FOR TM_TRANS';",
				"   EXECUTE IMMEDIATE v_stmt;",
				"",
				"   v_stmt := 'CREATE OR REPLACE SYNONYM TM_TRAN_LEGS_CURRENT FOR TM_TRAN_LEGS';",
				"   EXECUTE IMMEDIATE v_stmt;",			
				"",
				"END;",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)

	#---------------------------------------------------------------------------#
	def generateDB2SQLRefreshStdCurrentViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_STD_CURRENT_VIEWS)
		get_partition_proc = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		get_pending_proc = this.getObjectName(PROC_GET_PENDING_PARTITION)
		info_table_name = this.getPartitionInfoTableName()
		
		table_dyn_sql_locals = []
		for table_name in this.standard_table_names:
			var_name = this.getObjectName("v_next_<<TABLE>>_tstr", table_name)
			table_dyn_sql_locals.append("	DECLARE " + var_name + " VARCHAR(32672);")

		body = \
			[
				this.getProcedureHeader(proc_name, [get_partition_proc, get_pending_proc]),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE SQLCODE                        INT DEFAULT 0;",
				"	DECLARE v_current_partition_nr         INTEGER;",
				"	DECLARE v_current_partition_nr_str     VARCHAR(10);",
				"	DECLARE v_partition_nr                 VARCHAR(10);",
				"	DECLARE vg_fetch_status                INT;",
				"	DECLARE vg_exec_immediate              VARCHAR(32672);",
				table_dyn_sql_locals,
				"	DECLARE partitions_cursor CURSOR WITH HOLD WITH RETURN TO CALLER FOR",
				"		SELECT",
				"			CAST(RTRIM(CHAR(partition_nr)) AS VARCHAR(10))",
				"		FROM",
				"			tm_tv_partition_info",
				"		WHERE",
				"			(state = 0)",
				"		ORDER BY",
				"			partition_nr ASC;",
				"",
				"	CALL " + get_partition_proc + "(v_current_partition_nr);",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	SET v_current_partition_nr_str = CAST(RTRIM(CHAR(v_current_partition_nr)) AS VARCHAR(10));",
				"",
			]
		
		body = TSQLParserTools.Coalesce(body)
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.standard_table_names:
			var_name = this.getObjectName("v_next_<<TABLE>>_tstr", table_name)
			body.append("		SET " + var_name + " = 'CREATE VIEW "+table_name+"_current AS SELECT * FROM "+table_name+"_'||v_current_partition_nr_str;")
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"	OPEN partitions_cursor;",
				"",
				"	FETCH partitions_cursor INTO",
				"		v_partition_nr;",
				"	SET vg_fetch_status = SQLCODE;",
				"	-- Note that we're building the view up in the reverse order.  The current table will be first,",
				"	-- followed by the 'new' tables",
				"	WHILE (vg_fetch_status = 0)DO	",
			]
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
			
		body = []
		for table_name in this.standard_table_names:
			var_name = this.getObjectName("v_next_<<TABLE>>_tstr", table_name)
			body.append("		SET " + var_name + " = "+var_name+"||' UNION ALL SELECT * FROM " + table_name + "_' || v_partition_nr;")
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"		FETCH partitions_cursor INTO",
				"			v_partition_nr;",
				"		SET vg_fetch_status = SQLCODE;",
				"	END WHILE;",
				"",
				"	CLOSE partitions_cursor;",
				"",
				"	-- Implicit cursor deallocation for partitions_cursor",
				"",
				]
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.standard_table_names:
			table = this.template_tables[table_name]
			var_name = this.getObjectName("v_next_<<TABLE>>_tstr", table_name)
			upper_table_name = string.upper(table_name)
			body.append("	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "_CURRENT') = 1) THEN ")
			body.append("		SET vg_exec_immediate = 'DROP VIEW " + table_name + "_current';")
			body.append("		EXECUTE IMMEDIATE vg_exec_immediate;")
			body.append("	END IF;")
			body.append("")
			body.append("	SET vg_exec_immediate = "+var_name+";")
			body.append("")
			body.append("	EXECUTE IMMEDIATE vg_exec_immediate;")
			
			for privilege in table.getPrivileges():
			
				grant_stmt = this.removeObjectMarkup(privilege.toDB2SQLString().split("\n"))[0]
				grant_stmt = grant_stmt.replace(table_name, table_name + "_current")
				
				body.append("")
				body.append("	SET vg_exec_immediate = '"+ grant_stmt +"';")
				body.append("	EXECUTE IMMEDIATE vg_exec_immediate;")
			
			body.append("")
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
	#---------------------------------------------------------------------------#
	def generateDB2400SQLRefreshStdCurrentViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_STD_CURRENT_VIEWS)
		get_partition_proc = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		get_pending_proc = this.getObjectName(PROC_GET_PENDING_PARTITION)
		
		table_dyn_sql_locals = []
		for table_name in this.standard_table_names:
			var_name = this.getObjectName("v_next_<<TABLE>>_tstr", table_name)
			table_dyn_sql_locals.append("	DECLARE " + var_name + " VARCHAR(500);")

		body = \
			[
				this.getProcedureHeader(proc_name, [get_partition_proc, get_pending_proc]),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_current_partition_nr INT;",
				"	DECLARE v_next_partition_nr INT;"
				"	DECLARE v_next_partition_nr_str VARCHAR(10);",
				"	DECLARE v_stmt VARCHAR(32672);",
				"	DECLARE v_current_partition_nr_str VARCHAR(10);",
				table_dyn_sql_locals,
				"",
				"	CALL " + get_partition_proc + "(v_current_partition_nr);",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	SET v_current_partition_nr_str = RTRIM(CHAR(v_current_partition_nr));",
				"",
			]
		
		body = TSQLParserTools.Coalesce(body)
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		body = \
			[
				"	CALL " + get_pending_proc + "(v_next_partition_nr);",
				"	IF (v_next_partition_nr IS NULL) THEN",
			]
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		for table_name in this.standard_table_names:
			var_name = this.getObjectName("v_next_<<TABLE>>_tstr", table_name)
			body.append("		SET " + var_name + " = '';")
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"	ELSE",
				"		SET v_next_partition_nr_str = RTRIM(CHAR(v_next_partition_nr));"
			]
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
			
		body = []
		for table_name in this.standard_table_names:
			var_name = this.getObjectName("v_next_<<TABLE>>_tstr", table_name)
			body.append("		SET " + var_name + " = ' UNION ALL SELECT * FROM " + table_name + "_' || v_next_partition_nr_str;")
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"	END IF;",
				""
			]
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		body = []
		
		for table_name in this.standard_table_names:
			var_name = this.getObjectName("v_next_<<TABLE>>_tstr", table_name)
			upper_table_name = string.upper(table_name)
			body.append("	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "_CURRENT') = 1) THEN ")
			body.append("		SET v_stmt = 'DROP VIEW " + table_name + "_current';")
			body.append("		EXECUTE IMMEDIATE v_stmt;")
			body.append("	END IF;")
			body.append("")
			body.append("	SET v_stmt = 'CREATE VIEW " + table_name + "_current AS")
			body.append("		SELECT * FROM " + table_name + "_' || v_current_partition_nr_str || " + var_name +";")
			body.append("")
			body.append("	EXECUTE IMMEDIATE v_stmt;")
			
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]
			
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

	#===========================================================================#
	def generateTSQLRefreshIdentityCurrentViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_IDENTITY_CURRENT_VIEWS)
		get_partition_proc = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		get_pending_proc = this.getObjectName(PROC_GET_PENDING_PARTITION)
		proc_get_current_partition = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		
		body = \
			[
				this.getProcedureHeader(proc_name, [get_partition_proc, get_pending_proc, proc_get_current_partition]),
				"CREATE PROCEDURE " + proc_name,
				"	@current_partition_nr	INT",
				"AS",
				"BEGIN",
				"	--",
				"	-- Tables with identity columns are handled separately.",
				"	-- They cannot be partitioned over multiple tables for insertion purposes because",
				"	-- of the IDENTITY column.",
				"	--",
				"",
				"	-- This procedure can be called without knowing the current table.",
				"	-- (The parameter is passed in if it is known, as a performance optimization.)",
				"	IF (@current_partition_nr IS NULL)",
				"	BEGIN",
				"		EXEC " + get_partition_proc + " @current_partition_nr OUTPUT",
				"	END",
				"	IF (@current_partition_nr IS NULL)",
				"	BEGIN",
				"		RETURN",
				"	END",
				"",
				"	DECLARE @current_partition_nr_str VARCHAR(10)",
				"	SELECT @current_partition_nr_str = CONVERT(VARCHAR(10),@current_partition_nr)",
				""
			]
	
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

		body = []
		for table_name in this.exploded_table_names:
			table = this.template_tables[table_name]
			body.append("	EXEC('ALTER VIEW " + table_name + "_current AS SELECT * FROM " + table_name + "_'+ @current_partition_nr_str)")
			
			for privilege in table.getPrivileges():
				
				grant_stmt = this.removeObjectMarkup(privilege.toTSQLString().split("\n"))[0]
				grant_stmt = grant_stmt.replace(table_name, table_name + "_current")
				
				body += \
					[
						"	EXEC('" + grant_stmt + "')",
						""
					]
					
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		body = \
			[
				"END",
				"",
				this.getProcedureTrailer(proc_name)
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

	#---------------------------------------------------------------------------#
	def generatePLSQLRefreshIdentityCurrentViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_IDENTITY_CURRENT_VIEWS)

		body = \
			[
				this.getProcedureHeader(proc_name),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"	(v_current_partition_nr NUMBER)",
				"AS",
				"BEGIN",
				"	--",
				"	-- This is an empty proc. Because we're using Oracle's partitioned tables",
				"	-- we can simply create a view onto the table and use that. This view doesn't",
				"	-- need to be maintained. This proc is here for consistency.",
				"	--",
				"",
				"	NULL;		-- Null statement. Oracle doesn't like empty procs",
				"END;",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)
		
	#---------------------------------------------------------------------------#
	def generateDB2SQLRefreshIdentityCurrentViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_IDENTITY_CURRENT_VIEWS)
		get_partition_proc = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		get_pending_proc = this.getObjectName(PROC_GET_PENDING_PARTITION)
		
		body = \
			[
				this.getProcedureHeader(proc_name, [get_partition_proc, get_pending_proc]),
				"CREATE PROCEDURE " + proc_name + "(v_current_partition_nr	INT)",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_current_partition_nr_str VARCHAR(10);",
				"	DECLARE v_stmt VARCHAR(32672);",
				"",
				"	--",
				"	-- Tables with identity columns are handled separately.",
				"	-- They cannot be partitioned over multiple tables for insertion purposes because",
				"	-- of the IDENTITY column.",
				"	--",
				"",
				"	-- This procedure can be called without knowing the current table.",
				"	-- (The parameter is passed in if it is known, as a performance optimization.)",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		CALL " + get_partition_proc + "(v_current_partition_nr);",
				"	END IF;",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	SET v_current_partition_nr_str = RTRIM(CHAR(v_current_partition_nr));",
				""
			]
	
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		body = []
		
		for table_name in this.exploded_table_names:
			table = this.template_tables[table_name]
			upper_table_name = string.upper(table_name)
			body.append("	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "_CURRENT') = 1) THEN ")
			body.append("		SET v_stmt = 'DROP VIEW " + table_name + "_current';")
			body.append("		EXECUTE IMMEDIATE v_stmt;")
			body.append("	END IF;")
			body.append("")
			body.append("	SET v_stmt = 'CREATE VIEW " + table_name + "_current AS")
			body.append("		SELECT * FROM " + table_name + "_' || v_current_partition_nr_str;")
			body.append("")
			body.append("	EXECUTE IMMEDIATE v_stmt;")
			
			for privilege in table.getPrivileges():
			
				grant_stmt = this.removeObjectMarkup(privilege.toDB2SQLString().split("\n"))[0]
				grant_stmt = grant_stmt.replace(table_name, table_name + "_current")
				
				body.append("")
				body.append("	SET v_stmt = '"+ grant_stmt +"';")
				body.append("	EXECUTE IMMEDIATE v_stmt;")
				
			body.append("")
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		body = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

	#---------------------------------------------------------------------------#
	def generateDB2400SQLRefreshIdentityCurrentViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_IDENTITY_CURRENT_VIEWS)
		get_partition_proc = this.getObjectName(PROC_GET_CURRENT_PARTITION)
		get_pending_proc = this.getObjectName(PROC_GET_PENDING_PARTITION)
		
		body = \
			[
				this.getProcedureHeader(proc_name, [get_partition_proc, get_pending_proc]),
				"CREATE PROCEDURE " + proc_name + "(v_current_partition_nr	INT)",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_current_partition_nr_str VARCHAR(10);",
				"	DECLARE v_stmt VARCHAR(32672);",
				"",
				"	--",
				"	-- Tables with identity columns are handled separately.",
				"	-- They cannot be partitioned over multiple tables for insertion purposes because",
				"	-- of the IDENTITY column.",
				"	--",
				"",
				"	-- This procedure can be called without knowing the current table.",
				"	-- (The parameter is passed in if it is known, as a performance optimization.)",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		CALL " + get_partition_proc + "(v_current_partition_nr);",
				"	END IF;",
				"	IF (v_current_partition_nr IS NULL) THEN",
				"		RETURN 0;",
				"	END IF;",
				"",
				"	SET v_current_partition_nr_str = RTRIM(CHAR(v_current_partition_nr));",
				""
			]
	
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

		body = []
		
		for table_name in this.exploded_table_names:
			upper_table_name = string.upper(table_name)
			body.append("	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "_CURRENT') = 1) THEN ")
			body.append("		SET v_stmt = 'DROP VIEW " + table_name + "_current';")
			body.append("		EXECUTE IMMEDIATE v_stmt;")
			body.append("	END IF;")
			body.append("")
			body.append("	SET v_stmt = 'CREATE VIEW " + table_name + "_current AS")
			body.append("		SELECT * FROM " + table_name + "_' || v_current_partition_nr_str;")
			body.append("")
			body.append("	EXECUTE IMMEDIATE v_stmt;")
			
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		body = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

	#===========================================================================#
	def generateSQLRefreshAllViewsProc(this):
		proc_name = this.getObjectName(PROC_REFRESH_ALL_VIEWS)
		refresh_global = this.getObjectName(PROC_REFRESH_GLOBAL_VIEWS)
		refresh_std_current = this.getObjectName(PROC_REFRESH_STD_CURRENT_VIEWS)
		refresh_id_current = this.getObjectName(PROC_REFRESH_IDENTITY_CURRENT_VIEWS)

		body = \
			[
				this.getProcedureHeader(proc_name, [refresh_global, refresh_std_current, refresh_id_current]),
				"CREATE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	EXEC " + refresh_global,
				"	EXEC " + refresh_std_current,
				"	EXEC " + refresh_id_current + " NULL",
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_SQL_PROC_OUTPUT_FILE], body)
		
	#===========================================================================#
	# Generates manual control procs. These are procs intended for use by a user
	# to manually reset or drop various views. Essentially these allow the user
	# to reset the system to one of a number of known states.
	def generateManualProcs(this):
		this.generateTSQLManualDropAllProc()
		this.generatePLSQLManualDropAllProc()
		this.generateDB2SQLManualDropAllProc()
		this.generateDB2400SQLManualDropAllProc()
		
		this.generateTSQLManualResetProc()
		this.generatePLSQLManualResetProc()
		this.generateDB2SQLManualResetProc()
		this.generateDB2400SQLManualResetProc()

		this.generateTSQLManualRefreshProc()
		this.generateDB2SQLManualRefreshProc()
		# todo: PLSQL and DB2400SQL

	#===========================================================================#
	def generateTSQLManualDropAllProc(this):
		proc_name = this.getObjectName(PROC_MANUAL_DROP_ALL)
		proc_drop_partition = this.getObjectName(PROC_DROP_PARTITION)
		info_table_name = this.getPartitionInfoTableName()

		dependencies = [proc_drop_partition]

		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	-- This proc should only be called manually.",
				"	-- It is a utility to remove all the tables and the associated views.",
				"	-- It is typically used by the db_drop helper script to remove all existing",
				"	-- tables and views in order to get the database into a clean state.",
				"",
			]
			
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		this.writeFile(
			this.config[CFG_TSQL_PROC_OUTPUT_FILE], 
			this.generateTSQLManualDropAllHook(0))
			
		for table_name in this.config[CFG_TABLES].keys():
			body = \
				[
					"	-- Remove all views",
					"	IF EXISTS (SELECT * FROM sysobjects WHERE name = '" + table_name + "' AND type = 'V')",
					"		DROP VIEW " + table_name,
					"	IF EXISTS (SELECT * FROM sysobjects WHERE name = '" + table_name + "_current' AND type = 'V')",
					"		DROP VIEW " + table_name + "_current",
					""
				]
			this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"	-- Remove all partitions",
				"",
				"	DECLARE tables_cursor CURSOR LOCAL FOR",
				"		SELECT",
				"			CONVERT(VARCHAR(10), partition_nr)",
				"		FROM",
				"			" + this.getPartitionInfoTableName(),
				"		ORDER BY partition_nr",
				"",
				"	OPEN tables_cursor",
				"",
				"	DECLARE @partition_nr_str VARCHAR(10)",
				"",
				"	FETCH NEXT FROM tables_cursor INTO @partition_nr_str",
				"",
				"	WHILE @@FETCH_STATUS = 0",
				"	BEGIN",
				"		EXEC " + this.getObjectName(PROC_DROP_PARTITION) + " @partition_nr_str",
				"		FETCH NEXT FROM tables_cursor INTO @partition_nr_str",
				"	END",
				"",
				"	CLOSE tables_cursor",
				"	DEALLOCATE tables_cursor",
				"",
				"	-- Remove partition information table",
				"	DELETE FROM " + info_table_name,
			]
		
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		this.writeFile(
			this.config[CFG_TSQL_PROC_OUTPUT_FILE], 
			this.generateTSQLManualDropAllHook(1))

		body = \
			[
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]	
			
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

	#---------------------------------------------------------------------------#
	def generatePLSQLManualDropAllProc(this):
		proc_name = this.getObjectName(PROC_MANUAL_DROP_ALL)
		proc_drop_partition = this.getObjectName(PROC_DROP_PARTITION)
		info_table_name = this.getPartitionInfoTableName()
		
		dependencies = [proc_drop_partition]
		
		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"AS",
				"	object_cursor                   mosaic_types.refcur;",
				"	v_object_name                   VARCHAR2(100);",
				"	v_row_count                     NUMBER(10,0);",
				"BEGIN",
				"	-- This proc should only be called manually.",
				"	-- It is a utility to remove all the tables and the associated views.",
				"	-- It is typically used by the db_drop helper script to remove all existing",
				"	-- tables and views in order to get the database into a clean state.",
				"",
			]
			
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)
		
		this.writeFile(
			this.config[CFG_PLSQL_PROC_OUTPUT_FILE], 
			this.generatePLSQLManualDropAllHook(0))
		
		for table_name in this.config[CFG_TABLES].keys():
			body = \
				[
					"	--",
					"	-- Drop all existing partitioned tables. This drops associated partitions too.",
					"	--"
					"	BEGIN",
					"		SELECT 1 INTO v_row_count FROM DUAL WHERE",
					"			EXISTS(SELECT * FROM USER_TABLES WHERE TABLE_NAME = '" + string.upper(table_name) + "');",
					"		EXCEPTION",
					"			WHEN NO_DATA_FOUND THEN v_row_count := 0;",
					"	END;",
					"	IF (v_row_count = 1) THEN",
					"		EXECUTE IMMEDIATE('DROP TABLE " + string.upper(table_name) + "');",
					"	END IF;",
					""
				]
			this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"	--",
				"	-- Drop sequences separately (they're not dropped because they're not explicitly",
				"	-- associated with a table)",
				"	--"
			]
			
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)

		for table_name in this.exploded_table_names:
			seq_name = string.upper(SQLServerObjects.GetIdentitySequenceName(table_name))
			body = \
				[
					"	BEGIN",
					"		SELECT 1 INTO v_row_count FROM DUAL WHERE",
					"			EXISTS(SELECT * FROM USER_SEQUENCES WHERE SEQUENCE_NAME = '" + seq_name + "');",
					"		EXCEPTION",
					"			WHEN NO_DATA_FOUND THEN v_row_count := 0;",
					"	END;",
					"	IF (v_row_count = 1)",
					"	THEN",
					"		EXECUTE IMMEDIATE('DROP SEQUENCE " + seq_name + "');",
					"	END IF;",
					""
				]
			this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"	-- Cleanout the old partition information",
				"	DELETE FROM " + info_table_name + ";",
				"",
				"	COMMIT;",
			]
			
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)
		
		this.writeFile(
			this.config[CFG_PLSQL_PROC_OUTPUT_FILE], 
			this.generatePLSQLManualDropAllHook(1))

		body = \
			[
				"END;",
				this.getProcedureTrailer(proc_name),
				""
			]	
	
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)

	#---------------------------------------------------------------------------#
	def generateDB2SQLManualDropAllProc(this):
		proc_name = this.getObjectName(PROC_MANUAL_DROP_ALL)
		proc_drop_partition = this.getObjectName(PROC_DROP_PARTITION)
		info_table_name = this.getPartitionInfoTableName()

		dependencies = [proc_drop_partition]

		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL", 
				"BEGIN",
				"	--",
				"	-- This proc should only be called manually.",
				"	-- It is a utility to remove all the tables and the associated",
				"	-- views. It is typically used by the db_drop helper script to",
				"	-- remove all existing tables and views in order to get the",
				"	-- database into a clean state.",
				"	--",
				"",
				"	DECLARE SQLCODE INT DEFAULT 0;",
				"	DECLARE vg_fetch_status INT;",
				"	DECLARE v_stmt VARCHAR(256);",
				"	DECLARE v_partition_nr_str VARCHAR(10);",
				"",
				"	DECLARE table_cursor CURSOR FOR",
				"		SELECT",
				"			CAST(RTRIM(CHAR(partition_nr)) AS VARCHAR(10))",
				"		FROM",
				"			" + this.getPartitionInfoTableName(),
				"		ORDER BY partition_nr;",
				"",
			]
		
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		this.writeFile(
			this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], 
			this.generateDB2SQLManualDropAllHook(0))
		
		for table_name in this.config[CFG_TABLES].keys():
		
			upper_table_name = string.upper(table_name)
		
			body = \
				[
					"	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "') = 1) THEN",
					"		SET v_stmt = 'DROP VIEW " + upper_table_name + "';",
					"		EXECUTE IMMEDIATE v_stmt;",
					"	END IF;",
					"",
					"	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "_CURRENT') = 1) THEN",
					"		SET v_stmt = 'DROP VIEW " + upper_table_name + "_CURRENT';",
					"		EXECUTE IMMEDIATE v_stmt;",
					"	END IF;",
					""
				]
			this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"	OPEN table_cursor;",
				"",
				"	FETCH table_cursor INTO v_partition_nr_str;",
				"	SET vg_fetch_status = SQLCODE;",
				"",
				"	WHILE (vg_fetch_status = 0) DO",
				"		CALL " + this.getObjectName(PROC_DROP_PARTITION) + "(v_partition_nr_str);",
				"		FETCH table_cursor INTO v_partition_nr_str;",	
				"		SET vg_fetch_status = SQLCODE;",
				"	END WHILE;",
				"",
				"	-- Cleanout the old partition information",
				"	DELETE FROM " + info_table_name + ";",
			]
		
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		this.writeFile(
			this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], 
			this.generateDB2SQLManualDropAllHook(1))
		
		body = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		
	#---------------------------------------------------------------------------#
	def generateDB2400SQLManualDropAllProc(this):
		proc_name = this.getObjectName(PROC_MANUAL_DROP_ALL)
		proc_drop_partition = this.getObjectName(PROC_DROP_PARTITION)
		info_table_name = this.getPartitionInfoTableName()

		dependencies = [proc_drop_partition]

		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL", 
				"BEGIN",
				"	--",
				"	-- This proc should only be called manually.",
				"	-- It is a utility to remove all the tables and the associated",
				"	-- views. It is typically used by the db_drop helper script to",
				"	-- remove all existing tables and views in order to get the",
				"	-- database into a clean state.",
				"	--",
				"",
				"	DECLARE SQLCODE INT DEFAULT 0;",
				"	DECLARE vg_fetch_status INT;",
				"	DECLARE v_stmt VARCHAR(256);",
				"	DECLARE v_partition_nr_str VARCHAR(10);",
				"",
				"	DECLARE table_cursor CURSOR FOR",
				"		SELECT",
				"			CAST(RTRIM(CHAR(partition_nr)) AS VARCHAR(10))",
				"		FROM",
				"			" + this.getPartitionInfoTableName(),
				"		ORDER BY partition_nr;",
				"",
			]
		
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
		
		this.writeFile(
			this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], 
			this.generateDB2400SQLManualDropAllHook(0))
		
		for table_name in this.config[CFG_TABLES].keys():
		
			upper_table_name = string.upper(table_name)
		
			body = \
				[
					"	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "') = 1) THEN",
					"		SET v_stmt = 'DROP VIEW " + upper_table_name + "';",
					"		EXECUTE IMMEDIATE v_stmt;",
					"	END IF;",
					"",
					"	IF (PDF_VIEW_EXISTS(CURRENT SCHEMA, '" + upper_table_name + "_CURRENT') = 1) THEN",
					"		SET v_stmt = 'DROP VIEW " + upper_table_name + "_CURRENT';",
					"		EXECUTE IMMEDIATE v_stmt;",
					"	END IF;",
					""
				]
			this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"	OPEN table_cursor;",
				"",
				"	FETCH table_cursor INTO v_partition_nr_str;",
				"	SET vg_fetch_status = SQLCODE;",
				"",
				"	WHILE (vg_fetch_status = 0) DO",
				"		CALL " + this.getObjectName(PROC_DROP_PARTITION) + "(v_partition_nr_str);",
				"		FETCH table_cursor INTO v_partition_nr_str;",	
				"		SET vg_fetch_status = SQLCODE;",
				"	END WHILE;",
				"",
				"	DELETE FROM " + info_table_name + ";",
			]
	
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)
	
		this.writeFile(
			this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], 
			this.generateDB2400SQLManualDropAllHook(1))
			
		body = \
			[
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]
			
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

	#===========================================================================#
	def generateTSQLManualResetProc(this):
		proc_name = this.getObjectName(PROC_MANUAL_RESET)
		proc_manual_drop = this.getObjectName(PROC_MANUAL_DROP_ALL)
		proc_create_pending = this.getObjectName(PROC_CREATE_PENDING)
		proc_activate_pending = this.getObjectName(PROC_ACTIVATE_PENDING)
		proc_refresh_all_views = this.getObjectName(PROC_REFRESH_ALL_VIEWS)
		proc_refresh_std_current_views = this.getObjectName(PROC_REFRESH_STD_CURRENT_VIEWS)
		
		dependencies = [proc_manual_drop, proc_create_pending, proc_activate_pending, proc_refresh_all_views, proc_refresh_std_current_views]
		
		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	-- This proc should only be called manually.",
				"	-- It is a utility to remove all tables and the associated views, and get the system",
				"	-- into a known good state where the first table will be <table>_1 and the partition",
				"	-- information table will reflect this.",
				"",
				"	DECLARE @num_partitions_created INT",
				"",
				"	-- Ensure that the ANSI_PADDING is set to ON.",
				"	SET ANSI_PADDING ON",
				"",
				"	-- Remove existing tables and views",
				"	EXEC " + proc_manual_drop,
				"",
				"	-- Prepare new tables",
				"	EXEC " + proc_create_pending + " 1, @num_partitions_created OUTPUT",
				"",
			]
		
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
		for table_name in this.config[CFG_TABLES].keys():
			
			body = \
				[
					"	-- Creating view " + table_name,
					"	EXEC('CREATE VIEW " + table_name + " AS SELECT * FROM " + table_name + "_1')",
					"",
					"	EXEC('CREATE VIEW " + table_name + "_current AS SELECT * FROM " + table_name + "_1')",
					""
				]	
			
			this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

		body = \
			[
				"	-- Activate the new tables",
				"	EXEC " + proc_activate_pending,
				"",
				"	-- Refresh all views",
				"	EXEC " + proc_refresh_all_views,
				"",
				"	-- Update the current views to include the newly created tables",
				"	EXEC " + proc_refresh_std_current_views,
				"END",
				"",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
	#---------------------------------------------------------------------------#
	def generatePLSQLManualResetProc(this):
		proc_name = this.getObjectName(PROC_MANUAL_RESET)
		proc_manual_drop = this.getObjectName(PROC_MANUAL_DROP_ALL)
		proc_create_pending = this.getObjectName(PROC_CREATE_PENDING)
		proc_activate_pending = this.getObjectName(PROC_ACTIVATE_PENDING)
		proc_prepare_pending = this.getObjectName(PROC_PREPARE_PENDING)
		proc_refresh_std_current_views = this.getObjectName(PROC_REFRESH_STD_CURRENT_VIEWS)
		
		dependencies = [proc_manual_drop, proc_create_pending, proc_activate_pending, proc_prepare_pending, proc_refresh_std_current_views]

		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE OR REPLACE PROCEDURE " + proc_name,
				"AS",
				"	returned_rs				mosaic_types.refcur;",
				"BEGIN",
				"	-- This proc should only be called manually.",
				"	-- It is a utility to remove all tables and the associated views, and get the system",
				"	-- into a known good state where the first table will be <table>_1 and the partition",
				"	-- information table will reflect this.",
				"",
				"	-- Remove existing tables and partitions",
				"	" + proc_manual_drop + "();",
				"",
				"	-- Prepare new tables",
				"	" + proc_create_pending + "();",
				"",
				"	-- Activate the new tables",
				"	" + proc_activate_pending + "(returned_rs);",
				"",
				"	-- Prepare the next tables",
				"	--" + proc_prepare_pending + "();",					# ????
				"",
				"	-- Update the current views to include the newly created tables",
				"	" + proc_refresh_std_current_views + "();",
				"",
				"	COMMIT;",
				"END;",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], body)

	#---------------------------------------------------------------------------#
	def generateDB2SQLManualResetProc(this):
		proc_name = this.getObjectName(PROC_MANUAL_RESET)
		proc_manual_drop = this.getObjectName(PROC_MANUAL_DROP_ALL)
		proc_create_pending = this.getObjectName(PROC_CREATE_PENDING)
		proc_activate_pending = this.getObjectName(PROC_ACTIVATE_PENDING)
		proc_refresh_all_views = this.getObjectName(PROC_REFRESH_ALL_VIEWS)
		proc_refresh_std_current_views = this.getObjectName(PROC_REFRESH_STD_CURRENT_VIEWS)

		dependencies = [proc_manual_drop, proc_create_pending, proc_activate_pending, proc_refresh_all_views, proc_refresh_std_current_views]

		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"DYNAMIC RESULT SETS 1",
				"BEGIN",
				"	DECLARE v_num_partitions_created INT;",
				"",
				"	-- This proc should only be called manually.",
				"	-- It is a utility to remove all tables and the associated views, and get the system",
				"	-- into a known good state where the first table will be <table>_1 and the partition",
				"	-- information table will reflect this.",
				"",
				"	-- Remove existing tables and partitions",
				"	CALL " + proc_manual_drop + ";",
				"",
				"	-- Prepare new tables",
				"	CALL " + proc_create_pending + "(1,v_num_partitions_created);",
				"",
				"	-- Activate the new tables",
				"	CALL " + proc_activate_pending + ";",
				"",
				"	-- Prepare the next tables",
				"	CALL " + proc_refresh_all_views + ";",
				"",
				"	-- Update the current views to include the newly created tables",
				"	CALL " + proc_refresh_std_current_views + ";",
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
	#---------------------------------------------------------------------------#
	def generateDB2400SQLManualResetProc(this):
		proc_name = this.getObjectName(PROC_MANUAL_RESET)
		proc_manual_drop = this.getObjectName(PROC_MANUAL_DROP_ALL)
		proc_create_pending = this.getObjectName(PROC_CREATE_PENDING)
		proc_activate_pending = this.getObjectName(PROC_ACTIVATE_PENDING)
		proc_refresh_all_views = this.getObjectName(PROC_REFRESH_ALL_VIEWS)
		proc_refresh_std_current_views = this.getObjectName(PROC_REFRESH_STD_CURRENT_VIEWS)

		dependencies = [proc_manual_drop, proc_create_pending, proc_activate_pending, proc_refresh_all_views, proc_refresh_std_current_views]

		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name + "()",
				"LANGUAGE SQL",
				"BEGIN",
				"	DECLARE v_stmt VARCHAR(1000);",
				"",
				"	-- This proc should only be called manually.",
				"	-- It is a utility to remove all tables and the associated views, and get the system",
				"	-- into a known good state where the first table will be <table>_1 and the partition",
				"	-- information table will reflect this.",
				"",
				"	-- Remove existing tables and partitions",
				"	CALL " + proc_manual_drop + ";",
				"",
				"	-- Prepare new tables",
				"	CALL " + proc_create_pending + ";",
				"",
				"	-- Activate the new tables",
				"	CALL " + proc_activate_pending + ";",
				"",
				"	-- Prepare the next tables",
				"	CALL " + proc_refresh_all_views + ";",
				"",
				"	-- Update the current views to include the newly created tables",
				"	CALL " + proc_refresh_std_current_views + ";",
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], body)

	#===========================================================================#
	def generateTSQLManualRefreshProc(this):
		info_table = this.getPartitionInfoTableName()
		proc_name = this.getObjectName(PROC_MANUAL_REFRESH)
		proc_prepare_pending = this.getObjectName(PROC_PREPARE_PENDING)
		proc_drop_partition = this.getObjectName(PROC_DROP_PARTITION)
		proc_refresh_all_views = this.getObjectName(PROC_REFRESH_ALL_VIEWS)
		proc_create_partition_procs = this.getObjectName(PROC_CREATE_PARTITION_PROCS)
		proc_add_constraints = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)

		dependencies = [proc_prepare_pending, proc_drop_partition, proc_refresh_all_views, proc_create_partition_procs]
			
		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE " + proc_name,
				"AS",
				"BEGIN",
				"	DECLARE @active_partition INT",
				"	SELECT @active_partition = MAX(partition_nr) FROM " + info_table + " WHERE state=1",
				"",
				"	DECLARE @active_partition_str VARCHAR(30)",
				"	SELECT @active_partition_str = CONVERT(VARCHAR(30), @active_partition)",
				"",
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

		body = []		
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	IF (DBO.PDF_VIEW_EXISTS(DBO.PDF_CURRENT_SCHEMA(), '" + table_name + "') = 1)")
			body.append("	BEGIN")
			body.append("		EXEC('DROP VIEW " + table_name + "')")
			body.append("	END")
			body.append("")
			body.append("	DECLARE @" + table_name[:19] + "_view_def VARCHAR(8000)")
			body.append("		SELECT @" + table_name[:19] + "_view_def =")
			body.append("			'CREATE VIEW " + table_name + " AS SELECT * FROM " + table_name + "_'+ @active_partition_str")
			body.append("")
			
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

		body = []		
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	IF (DBO.PDF_VIEW_EXISTS(DBO.PDF_CURRENT_SCHEMA(), '" + table_name + "_current') = 1)")
			body.append("	BEGIN")
			body.append("		EXEC('DROP VIEW " + table_name + "_current')")
			body.append("	END")
			body.append("")
			body.append("	DECLARE @" + table_name[:19] + "_currview VARCHAR(8000)")
			body.append("		SELECT @" + table_name[:19] + "_currview =")
			body.append("			'CREATE VIEW " + table_name + "_current AS SELECT * FROM " + table_name + "_'+ @active_partition_str")
			body.append("")
			
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)		

		body = []
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	EXEC(@" + table_name[:19] + "_view_def)")
			body.append("")

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)

		body = []
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	EXEC(@" + table_name[:19] + "_currview)")
			body.append("")

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)			

		body = \
			[	
				"	DECLARE @num_pending_partitions INT",
				" 	SELECT @num_pending_partitions = COUNT(partition_nr) FROM " + info_table + " WHERE state = 0",
				"	DECLARE table_cursor CURSOR LOCAL FOR",
				"	SELECT partition_nr FROM " + info_table + " WHERE state=0",
				"",
				"	OPEN table_cursor",
				"	DECLARE @partition_nr INT",
				"	DECLARE @partition_nr_str VARCHAR(10)",
				"",
				"	FETCH NEXT FROM table_cursor INTO @partition_nr",
				"	WHILE @@FETCH_STATUS = 0",
				"	BEGIN",
				"		SELECT @partition_nr_str = CONVERT(VARCHAR(10), @partition_nr)",
				"		EXEC " + proc_drop_partition + " @partition_nr_str",
				"		DELETE FROM " + info_table + " WHERE partition_nr = @partition_nr",
				"",
				"		FETCH NEXT FROM table_cursor INTO @partition_nr",
				"	END",
				"",
				"	CLOSE table_cursor",
				"	DEALLOCATE table_cursor",
				"",
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)			

		primary_table = this.config[CFG_PRIMARY_TABLE]
		primary_col = this.config[CFG_TABLES][primary_table][IDX_PARTITION_COLUMN]
		body = \
			[	
				"",
				"	DECLARE @first_row_nr BIGINT",
				"	DECLARE @max_row_nr BIGINT",
				"	SELECT @first_row_nr = min_row_nr, @max_row_nr = max_row_nr",
				"	FROM "+info_table,
				"	WHERE partition_nr=@active_partition",
				"",
				"	DECLARE @last_row_nr BIGINT",
				"	SELECT @last_row_nr = MAX("+primary_col+")",
				"	FROM "+primary_table+"_current",
				"",
				"	IF (@last_row_nr IS NULL)",
				"	BEGIN",
				"		SELECT @last_row_nr=@first_row_nr",
				"	END",
				"",
				"	DECLARE @min_exploded_row_nr BIGINT",
				"	DECLARE @max_exploded_row_nr BIGINT",
				"	SELECT @min_exploded_row_nr = (@first_row_nr * 10)",
				"	-- Multiplication factor -1 so that no gaps in ranges",
				"	SELECT @max_exploded_row_nr = (@max_row_nr * 10) + 9",
				"",	
				"	UPDATE "+info_table, 
				"	SET max_row_nr=@last_row_nr",
				"	WHERE partition_nr=@active_partition",
				"",	
				"	DECLARE @alter_table_def VARCHAR(8000)",
			]
			
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	SELECT @alter_table_def = 'ALTER TABLE "+table_name+"_'+@active_partition_str+' DROP CONSTRAINT "+table_name+"_'+@active_partition_str+'_part_range'")
			body.append("	EXEC(@alter_table_def)")

		body.append("	EXEC "+proc_add_constraints+" @active_partition_str, @first_row_nr, @last_row_nr, @min_exploded_row_nr, @max_exploded_row_nr")

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)			

		system_property = this.config[CFG_PART_SIZE_PROP]
		partition_size_proc_name = this.getObjectName(PROC_GET_PARTITION_SIZE)

		body = \
			[
				"",
				"	DECLARE @partition_size INT",
				"	EXEC "+partition_size_proc_name+" @partition_size OUTPUT",
				"",
				"	-- figure out a size for the next partition so that the partitions still line up to the partition size",
				"	DECLARE @new_partition_size INT",
				"	IF @last_row_nr - @first_row_nr < @partition_size - @partition_size/100",
				"	BEGIN",
				"		-- in this case the next partition will be slightly smaller than the regular partition size",
				"		SELECT @new_partition_size = @partition_size - (@last_row_nr - @first_row_nr) -2",
				"	END",
				"	ELSE",
				"	BEGIN",
				"		-- in this case the next partition will be slightly larger than the regular partition size",
				"		SELECT @new_partition_size = @partition_size*2 - (@last_row_nr - @first_row_nr) -2",
				"	END",
				"",
				"	-- set the partition size system property to control the creation of the next partition",
				"	DECLARE @partition_size_str VARCHAR(20)",
				"",
				"	SELECT TOP 1",
				"		  @partition_size_str = value",
				"	FROM",
				"		cfg_system_properties",
				"	WHERE",
				"		property='"+system_property+"' AND enabled = 1",
				"",
				"	IF @partition_size_str IS NULL",
				"	BEGIN",
				"		INSERT INTO cfg_system_properties (application, property, value, enabled)",
				"		VALUES (NULL, '"+system_property+"', CONVERT(VARCHAR(30), @new_partition_size), 1)",
				"	END",
				"	ELSE",
				"	BEGIN",
				"		UPDATE cfg_system_properties SET value=CONVERT(VARCHAR(30), @new_partition_size) WHERE property='"+system_property+"'",
				"	END",
				"",
				"	-- create the next partition, using the calculated partition size",
				"	EXEC " + proc_prepare_pending + " 1",
				"",
				"	-- reset the partition size system property to it's prior state",
				"	IF @partition_size_str IS NULL",
				"	BEGIN",
				"		DELETE FROM cfg_system_properties WHERE property='"+system_property+"'",
				"	END",
				"	ELSE",
				"	BEGIN",
				"		UPDATE cfg_system_properties SET value=CONVERT(VARCHAR(30), @partition_size) WHERE property='"+system_property+"'",
				"	END",
				"",
				"	-- create any other pending partions required",
				"	EXEC " + proc_prepare_pending + " @num_pending_partitions",
				"",
				"	EXEC " + proc_create_partition_procs,
				"",
				"	EXEC " + proc_refresh_all_views,
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], body)
		
	#===========================================================================#
	def generateDB2SQLManualRefreshProc(this):
		info_table = this.getPartitionInfoTableName()
		proc_name = this.getObjectName(PROC_MANUAL_REFRESH)
		proc_prepare_pending = this.getObjectName(PROC_PREPARE_PENDING)
		proc_drop_partition = this.getObjectName(PROC_DROP_PARTITION)
		proc_refresh_all_views = this.getObjectName(PROC_REFRESH_ALL_VIEWS)
		proc_create_partition_procs = this.getObjectName(PROC_CREATE_PARTITION_PROCS)
		proc_add_constraints = this.getObjectName(PROC_ADD_PARTITION_CONSTRAINTS)

		dependencies = [proc_prepare_pending, proc_drop_partition, proc_refresh_all_views, proc_create_partition_procs]
			
		body = \
			[
				this.getProcedureHeader(proc_name, dependencies),
				"CREATE PROCEDURE tm_tv_manual_refresh()",
				"LANGUAGE SQL",
				"DYNAMIC RESULT SETS 2",
				"CALLED ON NULL INPUT",
				"BEGIN",
				"	DECLARE SQLCODE                        INT DEFAULT 0;",
				"	DECLARE v_active_partition             INTEGER;",
				"	DECLARE v_active_partition_str         VARCHAR(30);",
				"	DECLARE v_mod_active_partition_str     VARCHAR(30);",
				"	DECLARE v_num_pending_partitions       INTEGER;",
				"	DECLARE v_partition_nr                 INTEGER;",
				"	DECLARE v_partition_nr_str             VARCHAR(10);",
				"	DECLARE v_first_row_nr                 BIGINT;",
				"	DECLARE v_last_row_nr                  BIGINT;",
				"	DECLARE v_max_row_nr                   BIGINT;",
				"	DECLARE v_min_exploded_row_nr          BIGINT;",
				"	DECLARE v_max_exploded_row_nr          BIGINT;",
				"	DECLARE v_alter_table_def              VARCHAR(8000);",
				"	DECLARE v_partition_size               INTEGER;",
				"	DECLARE v_new_partition_size           INTEGER;",
				"	DECLARE v_partition_size_str           VARCHAR(20);",
				"	DECLARE vg_fetch_status                INT;",
				"	DECLARE vg_exec_immediate              VARCHAR(32672);",
			]
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
			
		body = []
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	DECLARE v_"+table_name[:19]+"_view_def        VARCHAR(8000);")
			body.append("	DECLARE v_"+table_name[:19]+"_currview        VARCHAR(8000);")
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)
		
		
		body = \
			[
				"	DECLARE table_cursor CURSOR WITH HOLD WITH RETURN TO CALLER FOR",
				"		SELECT",
				"			partition_nr",
				"		FROM",
				"			"+info_table,
				"		WHERE",
				"			(state = 0);",
				"	DECLARE cursor_next_row_nr CURSOR FOR v_prepared_stmt;",
				"",
				"	SELECT",
				"		MAX(partition_nr)",
				"	INTO",
				"		v_active_partition",
				"	FROM",
				"		"+info_table,
				"	WHERE",
				"		(state = 1);",
				"	SET v_active_partition_str = CAST(RTRIM(CHAR(v_active_partition)) AS VARCHAR(30));",
				"	SET v_mod_active_partition_str = CAST(RTRIM(CHAR(MOD(v_active_partition, 100))) AS VARCHAR(30));",
				"",
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		body = []		
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	IF (PDF_VIEW_EXISTS(PDF_CURRENT_SCHEMA(), '"+table_name+"') = 1) THEN")
			body.append("		SET vg_exec_immediate = 'DROP VIEW "+table_name+"';")
			body.append("		EXECUTE IMMEDIATE vg_exec_immediate;")
			body.append("	END IF;")
			body.append("	SET v_"+table_name[:19]+"_view_def = ('CREATE VIEW "+table_name+" AS SELECT * FROM "+table_name+"_'||v_active_partition_str);")
			body.append("")
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		body = []		
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	IF (PDF_VIEW_EXISTS(PDF_CURRENT_SCHEMA(), '"+table_name+"_current') = 1) THEN")
			body.append("		SET vg_exec_immediate = 'DROP VIEW "+table_name+"_current';")
			body.append("		EXECUTE IMMEDIATE vg_exec_immediate;")
			body.append("	END IF;")
			body.append("	SET v_"+table_name[:19]+"_currview = ('CREATE VIEW "+table_name+"_current AS SELECT * FROM "+table_name+"_'||v_active_partition_str);")
			body.append("")
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)		

		body = []
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	SET vg_exec_immediate = v_"+table_name[:19]+"_view_def;")
			body.append("	EXECUTE IMMEDIATE vg_exec_immediate;")
			body.append("")
			
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)

		body = []
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	SET vg_exec_immediate = v_"+table_name[:19]+"_currview;")
			body.append("	EXECUTE IMMEDIATE vg_exec_immediate;")
			body.append("")

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)			

		body = \
			[	
				"	SELECT",
				"		COUNT(partition_nr)",
				"	INTO",
				"		v_num_pending_partitions",
				"	FROM",
				"		"+info_table,
				"	WHERE",
				"		(state = 0);",
				"	OPEN table_cursor;",
				"	FETCH table_cursor INTO",
				"		v_partition_nr;",
				"	SET vg_fetch_status = SQLCODE;",
				"	WHILE (vg_fetch_status = 0)DO",
				"		SET v_partition_nr_str = CAST(RTRIM(CHAR(v_partition_nr)) AS VARCHAR(10));",
				"		CALL "+proc_drop_partition+" (v_partition_nr_str);",
				"		DELETE",
				"		FROM",
				"			"+info_table,
				"		WHERE",
				"			(partition_nr = v_partition_nr);",
				"		FETCH table_cursor INTO",
				"			v_partition_nr;",
				"		SET vg_fetch_status = SQLCODE;",
				"	END WHILE;",
				"	CLOSE table_cursor;",
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)			

		primary_table = this.config[CFG_PRIMARY_TABLE]
		primary_col = this.config[CFG_TABLES][primary_table][IDX_PARTITION_COLUMN]
		body = \
			[	
				"	SELECT",
				"		min_row_nr,max_row_nr",
				"	INTO",
				"		v_first_row_nr,v_max_row_nr",
				"	FROM",
				"		"+info_table,
				"	WHERE",
				"		(partition_nr = v_active_partition);",
				"",
				"	SET vg_exec_immediate = 'SELECT MAX(" + primary_col + ") FROM " + primary_table + "_'||CHAR(v_active_partition);",
				"	PREPARE v_prepared_stmt FROM vg_exec_immediate;",
				"	OPEN cursor_next_row_nr;",
				"	FETCH cursor_next_row_nr INTO v_last_row_nr;",
				"	CLOSE cursor_next_row_nr;",
				"",
				"	IF (v_last_row_nr IS NULL) THEN",
				"		SET v_last_row_nr = v_first_row_nr;",
				"	END IF;",
				"	SET v_min_exploded_row_nr = (v_first_row_nr*10);",
				"	SET v_max_exploded_row_nr = ((v_max_row_nr*10)+9);",
				"	UPDATE",
				"		"+info_table,
				"	SET",
				"		max_row_nr = v_last_row_nr",
				"	WHERE",
				"		(partition_nr = v_active_partition);",
			]
			
		for table_name in this.config[CFG_TABLES].keys():
			body.append("	SET v_alter_table_def = (((('ALTER TABLE "+table_name+"_'||v_active_partition_str)||' DROP CONSTRAINT "+this.getShortSynonym(table_name)+"_')||v_mod_active_partition_str)||'_rc');")
			body.append("	SET vg_exec_immediate = v_alter_table_def;")
			body.append("	EXECUTE IMMEDIATE vg_exec_immediate;")

		body.append("	CALL "+proc_add_constraints+" (v_active_partition_str, v_first_row_nr, v_last_row_nr, v_min_exploded_row_nr, v_max_exploded_row_nr);")

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)			

		system_property = this.config[CFG_PART_SIZE_PROP]
		partition_size_proc_name = this.getObjectName(PROC_GET_PARTITION_SIZE)

		body = \
			[
				"",
				"	CALL "+partition_size_proc_name+" (v_partition_size);",
				"",
				"	IF ((v_last_row_nr-v_first_row_nr) < (v_partition_size-(v_partition_size/100))) THEN",
				"		SET v_new_partition_size = ((v_partition_size-(v_last_row_nr-v_first_row_nr))-2);",
				"	ELSE",
				"		SET v_new_partition_size = (((v_partition_size*2)-(v_last_row_nr-v_first_row_nr))-2);",
				"	END IF;",
				"	SELECT",
				"		value",
				"	INTO",
				"		v_partition_size_str",
				"	FROM",
				"		cfg_system_properties",
				"	WHERE",
				"		((property = '"+system_property+"') AND (enabled = 1))",
				"	FETCH FIRST 1 ROW ONLY;",
				"	IF (v_partition_size_str IS NULL) THEN",
				"		INSERT INTO",
				"			cfg_system_properties",
				"			(",
				"			application,",
				"			property,",
				"			value,",
				"			enabled",
				"			)",
				"		VALUES (NULL, '"+system_property+"', CAST(RTRIM(CHAR(v_new_partition_size)) AS VARCHAR(30)), 1);",
				"	ELSE",
				"		UPDATE",
				"			cfg_system_properties",
				"		SET",
				"			value = CAST(RTRIM(CHAR(v_new_partition_size)) AS VARCHAR(30))",
				"		WHERE",
				"			(property = '"+system_property+"');",
				"	END IF;",
				"	CALL tm_tv_prepare_pending (1);",
				"	IF (v_partition_size_str IS NULL) THEN",
				"		DELETE",
				"		FROM",
				"			cfg_system_properties",
				"		WHERE",
				"			(property = '"+system_property+"');",
				"	ELSE",
				"		UPDATE",
				"			cfg_system_properties",
				"		SET",
				"			value = CAST(RTRIM(CHAR(v_partition_size)) AS VARCHAR(30))",
				"		WHERE",
				"			(property = '"+system_property+"');",
				"	END IF;",
				"	CALL " + proc_prepare_pending + " (v_num_pending_partitions);",
				"	CALL " + proc_create_partition_procs+";",
				"	CALL " + proc_refresh_all_views+";",
				"END",
				this.getProcedureTrailer(proc_name),
				""
			]

		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], body)			
		
	#---------------------------------------------------------------------------#
	# Generates the required scripts to be used by the install framework to 
	# install a partitioned table.
	#
	# This requires the following scripts: 
	#
	#	1. Partition table definitions to be generated so that each of the 
	#		partition tables can be upgraded at install time i.e. additional 
	#		columns ect.
	#  2. Partition table stored procedure definitions to update any of the 
	#		stored procedures associated with a partition. The stored procedures
	#		will be dropped and recreated at installation time.
	#
	# The various table and stored procedure names need to be marked up to allow
	# the installer to replace them at installation time i.e. the list of active
	# partitions, and hence table and stored procedure names, is only determined 
	# at runtime by evaluating the <<GROUP>>_partition_info table.
	def generateMinorUpgradeScripts(this):
		
		for table_name in this.template_tables.keys():
			table = this.template_tables[table_name]
			
			this.generateTSQLMinorUpgradeTableScripts(table)
			this.generatePLSQLMinorUpgradeTableScripts(table)
			this.generateDB2SQLMinorUpgradeTableScripts(table)
			this.generateDB2400SQLMinorUpgradeTableScripts(table)
			
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], this.generateTSQLMinorUpgradeProcScripts())
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], this.generatePLSQLMinorUpgradeProcScripts())
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], this.generateDB2SQLMinorUpgradeProcScripts())
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], this.generateDB2400SQLMinorUpgradeProcScripts())
		
	#---------------------------------------------------------------------------#
	# Returns the minor upgrade table definition for the specified table and
	# language.
	def getMinorUpgradeTableDefinition(this, table, language):
		
		table_name = table.getName()
		
		# Set the TSQLParser values to ensures that the scripts target the
		# upgrade registry.
		table.setRenderIdentityFn(0)
		table.setTargetUpgradeFramework(1)
		
		# Retrieve the correct SQL statement definition from the table object.
		if (language == "TSQL"):
			table_defn = string.split(table.toTSQLString(), "\n")[1:-1]
		elif (language == "PLSQL"):
			table_defn = string.split(table.toPLSQLString(), "\n")[1:-1]
		elif (language == "DB2SQL"):
			table_defn = string.split(table.toDB2String(), "\n")[1:-1]
		elif (language == "DB2400SQL"):
			table_defn = string.split(table.toDB2400String(), "\n")[1:-1]
		else:
			this.die("Unknown language: " + language)
			
		# Add the __PARTITION_NR__ placemarker which will be replaced during the
		# installation.
		table_defn = this.multiLineFindAndReplace(table_defn, table_name, table_name + "___PARTITION_NR__")
		
		# Update the column statements to include the partition info table name.
		# A regular expression is used for this.
		
		REGEXP_BEGIN_ATTRIB = re.compile('--\[BEGIN ATTRIBUTE: (\S+?)\((\S+?)\) ID\((\d+)\)\]--')
		# group 1 = attrib type
		# group 2 = attrib name
		# group 3 = attrib id

		REGEXP_END_ATTRIB = re.compile('--\[END ATTRIBUTE: ID\((\d+)\)\]--')
		# group 1 = attrib id
		
		REGEXP_BEGIN_PRIVILEGE = re.compile('--\[BEGIN PRIVILEGE: TYPE\((\S+?)\) GRANTEE\((\S+?)\) ID\(\S+?\)\]--')
		# group 1 = privilege type
		# group 2 = privilege grantee
		# group 3 = privilege id
		
		REGEXP_END_PRIVILEGE = re.compile('--\[END PRIVILEGE: ID\((\S+?)\)\]--')
		# group 1 = privilege id
		
		REGEXP_ADD_COLUMN = re.compile("\{call ur_add_column\(\'(.*?)\', \'(.*?)\', \'(.*?)\'\)\}")
		# group 1 = table name
		# group 2 = column name
		# group 3 = column definition
		
		REGEXP_ADD_PRIMARY_KEY = re.compile("\{call ur_add_primary_key\(\'(.*?)\', \'(.*?)\', \'(.*?)\'\)\}")
		# group 1 = table name
		# group 2 = column name
		# group 3 = column definition
		
		found_attrib_defn = False
		found_privilege_defn = False
		
		found_column_defn = False
		
		parsed_table_defn = []
		
		for line in table_defn:
			if ((not found_attrib_defn) and (not found_privilege_defn)):
				match = REGEXP_BEGIN_ATTRIB.search(line)
				if (match is not None):
					found_attrib_defn = True
					if (match.group(1) == "COLUMN"):
						parsed_table_defn.append(line)
						found_column_defn = True	
					continue
				
				match = REGEXP_BEGIN_PRIVILEGE.search(line)
				if (match is not None):
					found_privilege_defn = True
					continue
				
				parsed_table_defn.append(line)
			else:
				if (found_attrib_defn):
					
					match = REGEXP_END_ATTRIB.search(line)
					if (match is not None):
						if (found_column_defn):
							parsed_table_defn.append(line)
							found_column_defn = False
						found_attrib_defn = False
						continue
					
					match = REGEXP_ADD_COLUMN.search(line)
					if (match is not None):
						parsed_table_defn.append("{call ur_add_partition_column('%s', '%s', '%s', '%s')}" % (
							this.getPartitionInfoTableName(), 	
							match.group(1), 
							match.group(2), 
							match.group(3)))
				else:
					match = REGEXP_END_PRIVILEGE.search(line)
					if (match is not None):
						found_privilege_defn = False
				
		return parsed_table_defn
						
	#---------------------------------------------------------------------------#
	# Generates the TSQL minor upgrade table scripts for each of the partitioned
	# tables.
	#
	# The wildcard "__PARTITION_NR__" is appended to the the table name, allowing
	# the correct partion number to be specified at run time.
	def generateTSQLMinorUpgradeTableScripts(this, table):
				
		table_name = table.getName()	
				
		table_defn = this.getMinorUpgradeTableDefinition(table, "TSQL")
		
		output = \
			[
				"",
				this.getObjectHeader("TABLE", this.getObjectName(GROUP_PARTITION_TABLE).upper(), table_name + PARTITION_PLACEHOLDER),
				table_defn,
				this.getObjectTrailer("TABLE", table_name),
				"",
			]
		
		this.writeFile(this.config[CFG_TSQL_PROC_OUTPUT_FILE], output)
		
	#---------------------------------------------------------------------------#
	# Generates the PLSQL minor upgrade table scripts for each of the partitioned
	# tables.
	#
	# The wildcard "__PARTITION_NR__" is appended to the the table name, allowing
	# the correct partion number to be specified at run time.
	def generatePLSQLMinorUpgradeTableScripts(this, table):
		
		table_name = table.getName()	
				
		table_defn = this.getMinorUpgradeTableDefinition(table, "PLSQL")
		
		output = \
			[
				"",
				this.getObjectHeader("TABLE", this.getObjectName(GROUP_PARTITION_TABLE).upper(), table_name + PARTITION_PLACEHOLDER),
				table_defn,
				this.getObjectTrailer("TABLE", table_name),
				"",
			]
		
		this.writeFile(this.config[CFG_PLSQL_PROC_OUTPUT_FILE], output)
	
	#---------------------------------------------------------------------------#
	# Generates the DB2SQL minor upgrade table scripts for each of the 
	# partitioned tables.
	#
	# The wildcard "__PARTITION_NR__" is appended to the the table name, allowing
	# the correct partion number to be specified at run time.
	def generateDB2SQLMinorUpgradeTableScripts(this, table):
		
		table_name = table.getName()	
				
		table_defn = this.getMinorUpgradeTableDefinition(table, "DB2SQL")
		
		output = \
			[
				"",
				this.getObjectHeader("TABLE", this.getObjectName(GROUP_PARTITION_TABLE).upper(), table_name + PARTITION_PLACEHOLDER),
				table_defn,
				this.getObjectTrailer("TABLE", table_name),
				"",
			]
		
		this.writeFile(this.config[CFG_DB2SQL_PROC_OUTPUT_FILE], output)
		
	#---------------------------------------------------------------------------#
	# Generates the DB2400SQL minor upgrade table scripts for each of the 
	# partitioned tables.
	#
	# The wildcard "__PARTITION_NR__" is appended to the the table name, allowing
	# the correct partion number to be specified at run time.
	def generateDB2400SQLMinorUpgradeTableScripts(this, table):
		
		table_name = table.getName()	
				
		table_defn = this.getMinorUpgradeTableDefinition(table, "DB2400SQL")
		
		output = \
			[
				"",
				this.getObjectHeader("TABLE", this.getObjectName(GROUP_PARTITION_TABLE).upper(), table_name + PARTITION_PLACEHOLDER),
				table_defn,
				this.getObjectTrailer("TABLE", table_name),
				"",
			]
		
		this.writeFile(this.config[CFG_DB2400SQL_PROC_OUTPUT_FILE], output)
		
	#---------------------------------------------------------------------------#
	# Generates the TSQL minor upgrade table scripts for each of the partitioned 
	# tables.
	#
	# Subclasses should implement this method to provide tha required partitioned
	# table stored procedure definitions. All references to partitioned tables
	# and stored procedures should wildcard the partition number using the
	# "__PARTITION_NR__" string.
	def generateTSQLMinorUpgradeProcScripts(this):
		return []
	
	#---------------------------------------------------------------------------#
	# Generates the PLSQL minor upgrade table scripts for each of the 
	# partitioned tables.
	#
	# Subclasses should implement this method to provide tha required partitioned
	# table stored procedure definitions. All references to partitioned tables
	# and stored procedures should wildcard the partition number using the
	# "__PARTITION_NR__" string.
	def generatePLSQLMinorUpgradeProcScripts(this):
		return []
	
	#---------------------------------------------------------------------------#
	# Generates the DB2SQL minor upgrade table scripts for each of the 
	# partitioned tables.
	#
	# Subclasses should implement this method to provide tha required partitioned
	# table stored procedure definitions. All references to partitioned tables
	# and stored procedures should wildcard the partition number using the
	# "__PARTITION_NR__" string.
	def generateDB2SQLMinorUpgradeProcScripts(this):
		return []
		
	#---------------------------------------------------------------------------#
	# Generates the DB2400SQL minor upgrade table scripts for each of the 
	# partitioned tables.
	#
	# Subclasses should implement this method to provide tha required partitioned
	# table stored procedure definitions. All references to partitioned tables
	# and stored procedures should wildcard the partition number using the
	# "__PARTITION_NR__" string.
	def generateDB2400SQLMinorUpgradeProcScripts(this):
		return []
	
	#---------------------------------------------------------------------------#
	# Writes any SQLDoc documentation associated with the template tables
	# out to the given directory.
	def generateSQLDoc(this, sqldoc_dir, stylesheet=None):
		for table_name in this.template_tables.keys():
			table = this.template_tables[table_name]

			# Write out a SQLDoc HTML file if this object as a SQLDoc comment
			sqldoc = table.getSQLDoc()
			if (sqldoc is not None):
				
				if (not os.path.exists(sqldoc_dir)):
					# Make a directory for any generated SQLDoc documentation if
					# it doesn't already exist.
					os.makedirs(sqldoc_dir)
						
				sqldoc_file = os.path.join(sqldoc_dir, table.getName().lower()+".html")
				TSQLParserTools.writeFile(sqldoc_file, sqldoc.toHTML(stylesheet), append=0)

	#===========================================================================#
	# Java Class Generation																		 #
	#===========================================================================#

	#===========================================================================#
	def formatJavaConstant(this, name, value):
		java_type = ""
		java_value = ""
		if (type(value) == types.IntType):
			java_type = "int"
			java_value = str(value)
		else:
			java_type = "String"
			java_value = '"' + value + '"'
			
		java_type = TSQLParserTools.RightPad(java_type, 8, " ")
		name = TSQLParserTools.RightPad(name, 40, " ")
		
		return "public static final " + java_type + " " + name + " = " + java_value + ";"

	#===========================================================================#
	def generateJavaConstantClass(this, modifiers, class_name, java_names):
		lines = \
			[
			modifiers + "class " + class_name,
			"{"
			]
			
		java_names_keys = java_names.keys()
		java_names_keys.sort()
		for java_constant in java_names_keys:
			value = java_names[java_constant]
			if (type(value) == types.DictType):
				# Render it as a subclass
				inner_class = this.generateJavaConstantClass("public static ", java_constant, value)
				lines.append("")
				lines.append(TSQLParserTools.TabOutLines(1, inner_class))
			else:
				# Constant
				if (type(value) == types.StringType):
					value = this.getObjectName(value)
				lines.append("\t" + this.formatJavaConstant(java_constant, value))
			
		lines.append("}")
		return TSQLParserTools.Coalesce(lines)

	#===========================================================================#
	def generateJavaConstantsClassFile(this):
		class_name = this.config[CFG_JAVA_CONSTANTS_CLASS]
		java_file = class_name + ".java"
		
		gen_time = time.strftime("%H:%M:%S %d/%m/%Y", time.localtime(time.time()))
		year = time.strftime("%Y", time.localtime(time.time()))
		package_declaration = ""
		if (this.config[CFG_JAVA_PACKAGE] is not None):
			package_declaration = "package " + this.config[CFG_JAVA_PACKAGE] + ";"
		
		body = \
			[
			"/*----------------------------------------------------------------------------*\\",
			" *                                                                            *",
			" * S1 International IP Holdings Ltd                                           *",
			" * Registration number: 6247089                                               *",
			" * Registered address: 2 City Place, Beehive Ring Road,                       *",
			" *                     Gatwick, West Sussex, RH6 0PA                          *",
			" * Registered in England & Wales                                              *",
			" * Copyright © "+year+". S1 International IP Holdings Ltd. All rights reserved.   *",
			" *                                                                            *",
			" * THIS SOFTWARE MAY NOT BE COPIED OR DISTRIBUTED IN ANY FORM WITHOUT THE     *",
			" * WRITTEN PERMISSION OF S1.                                                  *",
			" *                                                                            *",
			"\\*----------------------------------------------------------------------------*/",
				"",
				package_declaration,
				"",
				"/**",
				" * Automatically generated by PartitionedTables.py at " + gen_time,
				" */",
				this.generateJavaConstantClass("", class_name, this.getJavaNamesMap())
			]
		
		this.writeFile(java_file, body, append=0)	

	#---------------------------------------------------------------------------
	def generate(this):
		for table_name in this.config[CFG_TABLES].keys():		
			template_sql_file = this.getSourceFile(this.config[CFG_TABLES][table_name][IDX_SQL_TEMPLATE_FILE])
			
			if (not os.path.exists(template_sql_file)):
				this.die("Template sql file '" + template_sql_file + "' does not exist")
		
			if (this.parsed_files.has_key(template_sql_file)):
				continue
				
			parser = TSQLParser.TSQLParser()
			parser.setInitialObjectID(this.getNextID())
			this.parsed_files[template_sql_file] = 1
			parser.setTargetUpgradeFramework(False)
			object_map = parser.parseSQLFile(template_sql_file)
			
			warnings = parser.getWarnings()
			if (len(warnings) > 0):
				sys.stderr.write("----[ " + str(len(warnings)) + " warning(s) ]" + TSQLParserTools.RightPad("", 60, '-') + "\n")
				for warning in warnings:
					sys.stderr.write(str(warning) + "\n")
		
			this.getTemplateTables(object_map[TSQLParser.TSQLParser.OBJ_TABLES])

		#
		# Check we have everything we need.
		#
		this.validateTables()
		
		#
		# Calls below this point are responsible for producing the various 
		# platform specific renditions of the partitioned view supporting stored 
		# procedures.
		#
		this.writeHeaders()
		#this.generateDummyTemplateTablesAndViews()
		this.generatePartitionInfoTables()
		this.generateGetPartitionInfoProcs()
		this.generateGetPartitionSizeProcs()
		this.generateAddConstraintsProcs()
		this.generateCreationProcs()
		this.generateDestructionProcs()
		this.generateRefreshViewsProcs()
		this.generateManualProcs()
		#this.generateMinorUpgradeScripts()
		this.writeTrailers()

		#
		# Generate the required Java classes.
		#
		this.generateJavaConstantsClassFile()
