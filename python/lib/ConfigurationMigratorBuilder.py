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
import StringIO

#-----------------------------------------------------------------------------

#=============================================================================
#
# This is the main class and is used to generate the output related to the
# registration of the applications database tables with the Postilion
# Configuration Migrator application.
#
# This will produce the following output:
#	1. Platform dependant SQL scripts that must be run against both the
#		subscriber and publisher data sources to register the application,
#		tables, columns and associated handlers with Configuration Migrator.
#	2. A HTML document that describes how the application is registered 
#		with Configuration Migrator. This can be included in the application
#		user guide.
# 	
#=============================================================================

class ConfigurationMigratorBuilder:

	#--------------------------------------------------------------------------

	def __init__(this, build_output_dir, config):
		this.build_output_dir = build_output_dir
		this.config = config

		this.sh = Shell.Shell()
		this.sql_writers = {}
		this.sql_output_dir = None

	#--------------------------------------------------------------------------
	# Builds all of the content based on the specified configuration.
	def build(this):
		this.buildSQLScripts()
		this.buildDocumentation()
		
	#--------------------------------------------------------------------------
	# Builds the HTML document that describes the specified configuration.
	def buildDocumentation(this):
		class DocumentBuilder:
			def __call__(self):
				# Helper method for generating the HTML for a list of items.
				def writeList(lead_in, items=[]):
					buffer = StringIO.StringIO()
					buffer.write(lead_in)
					buffer.write("<ul>")

					for item in items:
						buffer.write("<li class=\"mvd-P\">" + item + "</li>")
				
					buffer.write("</ul>")			

					return buffer.getvalue()
				
				# Helper method for generating the HTML for a table row.
				def writeTableRow(column_values=[]):
					buffer = StringIO.StringIO()
					buffer.write("<tr>")

					for value in column_values:
						buffer.write("<td valign=top><p>" + value + "</p></td>")

					buffer.write("</tr>")
					return buffer.getvalue()	
			
				# Create a buffer for storing the HTML which will be written
				# out to file at a later stage.
				html_buffer = StringIO.StringIO()

				# Go through each of the tables in the configuration and generate
				# the appropriate HTML to describe each table entry as a row
				# in a HTML table.
				for table_entry in this.config["Tables"]:

					table_name = table_entry[0]
					table_cfg = table_entry[1]
					
					# We are generating the appropriate HTML for rows in a table with the
					# following columns:
					#
					# 1. Table name
					# 2. List of monitored columns
					# 3. List of column handlers		
					# 4. Row handler
					#
				
					# List of monitored columns

					columns = table_cfg["MonitoredColumns"]

					if ("*" in columns):
						column_str = "All columns"
					else:
						column_str = writeList(
							"The following columns from the table are registered:", 
							columns)
					
					# List of column handlers

					column_handlers = table_cfg["ColumnHandlers"]

					if (len(column_handlers) == 0):
						column_handler_str = "-"
					else:
						handled_columns = []
						for column_handler in column_handlers:
							handled_columns.append(column_handler[0] + " (" + column_handler[1] + ")")

						column_handler_str = writeList(
							"Column handlers are registered for the following columns:",
							handled_columns) 
				
					# Row handler
					row_handler_def = None
					if (table_cfg.has_key("RowHandlerDef")):
						row_handler_def = table_cfg["RowHandlerDef"]

					if (row_handler_def is None):
							row_handler_str = "-"
					else:
						row_handler_filter_id = 0
						if (row_handler_def.has_key("FilterID")):
							row_handler_filter_id = row_handler_def["FilterID"]
						row_handler_str = "CM ROW HANDLER:" + row_handler_def["Name"] + " (Filter ID: " + str(row_handler_filter_id) + ")"

					# Add the HTML for the table row to the buffer.
					html_buffer.write(
						writeTableRow(
							[
								table_name, 
								column_str, 
								column_handler_str, 
								row_handler_str
							]))
				
				# Create the output file by performing the appropriate replacements on
				# the template.
				source = this.sh.joinPaths(
					this.config["TemplateDir"],
					"config_migrator_registration_template.htm")

				target = doc_output_file

				this.sh.sedFile(
					source, 
					target, 
					[
						(
							"__APP_NAME__", 
							this.config["ApplicationName"]
						),
						(
							"__TABLE_ROWS__", 
							html_buffer.getvalue()
						),
						(
							"__STYLE_SHEET__", 
							this.config["Stylesheet"]
						),
					])

		# If the Documentation key is None then do not build any
		# documentation.
		doc_output_file = this.config["Documentation"]
		
		if doc_output_file is None:
			return
		
		# Invoke writeToFile with the method to invoke for the actual writing
		this.sh.writeToFile(DocumentBuilder(), doc_output_file)
		
	#--------------------------------------------------------------------------
	# Builds the platform dependant SQL scripts that must be run to register
	# the application, tables, columns and associated handlers with 
	# Configuration Migrator.
	def buildSQLScripts(this):

		this.sh.logHeader("Configuration Migrator SQL Scripts")
		
		config_migrator_table_cfg = this.config["Tables"]
		
		# Obtain the application name and version, this is needed by the Config Migrator tables
		app_name = this.config["ApplicationName"]
		app_version = this.config["ApplicationMajorVersion"] + "." + this.config["ApplicationMinorVersion"] + "." + this.config["ApplicationServicePack"]
		
		# Write the string buffer to a file in the build folder
		this.sql_output_dir = this.sh.joinPaths(this.build_output_dir, "sql")
			
		# Delete the contents of the folder if it already exists, and recreate the output directory
		this.sh.delDir(this.sql_output_dir)
		this.sh.makeAllDirs(this.sql_output_dir)
		
		# initialise all the necessary SQL writers
		for table_entry in config_migrator_table_cfg:
			datasource_name = table_entry[1]["DataSource"]
			this.initSqlWriters(datasource_name)

		# Register the application with the Configuration Migrator
		this.registerApplication(app_name, app_version)

		# Cycle through the tables specified under the 'ConfigMigrator' key
		# Register these tables and the columns specified under these tables
		for table_entry in config_migrator_table_cfg:
			this.registerTable(table_entry)
		
		this.closeSqlWriters() 
	
 	#--------------------------------------------------------------------------
	# Adds the specified SqlWriter instance to the global list of SqlWriter
	# instances.
	def initSqlWriters(this, datasource_name = None):
		
		if (this.sql_writers.has_key(datasource_name)):
			return this.sql_writers[datasource_name]
		
		file_name = "config_migrator"
		if (not (datasource_name is None)):
			file_name = file_name + "_" + datasource_name;
		
		datasource_writers = \
			(				
				TSQLWriter(this.sh.joinPaths(this.sql_output_dir , file_name + ".tsql")),
				DB2SQLWriter(this.sh.joinPaths(this.sql_output_dir , file_name + ".db2sql"))
			)
		
 		this.sql_writers[datasource_name] = datasource_writers
 		
 		return datasource_writers

 	#--------------------------------------------------------------------------
	# Closes each of the global SqlWriter instances. This will close the
	# the file associated with each SqlWriter.
	def closeSqlWriters(this):

		for datasource_name in this.sql_writers:
			for writer in this.sql_writers[datasource_name]:
				writer.close();

 	#--------------------------------------------------------------------------
	# Utility method to call the appropriate methods on each of the 
	# registered SqlWriter instances to generate the appropriate SQL for
	# registering the application with Configuration Migrator.
	def registerApplication(this, app_name, app_version):
		
		# Using '1' as the 3rd parameter enables this application for Config
		# Migrator
		for datasource_name in this.sql_writers:
			for writer in this.sql_writers[datasource_name]:
				comment = "Configuration Migrator SQL scripts " + \
					"for: " + app_name + " " + app_version
				
				if (not (datasource_name is None)):
					comment = comment + " [" + datasource_name + "]"
				
				writer.writeHeaderComment(comment)
				writer.executeStoredProc(
					"cm_register_app", 
					["'" + app_name + "'", "'" + app_version + "'", "1"])

 	#--------------------------------------------------------------------------
	# Utility method to call the appropriate methods on each of the registered
	# SqlWriter instances to generate the appropriate SQL for registering a
	# row handler for the specified table with Configuration Migrator.
	def registerRowHandler(this, row_handler):
		return

	#--------------------------------------------------------------------------
	# Utility method to call the appropriate methods on each of the registered
	# SqlWriter instances to generate the appropriate SQL for registering a
	# column handler for the specified table with Configuration Migrator.
	def registerColumnHandler(this, table_name, column_handler, datasource_name = None):

		if not(column_handler[2] == None):
			user_param = "'" + column_handler[2] + "'"
		else:
			user_param = "NULL"

		application_name = this.config["ApplicationName"]
		filter_id = str(column_handler[3])
		column_name = column_handler[0]
		column_handler_name = column_handler[1]
		
		for writer in this.sql_writers[datasource_name]:
			writer.write("")
			writer.writeComment("Registration of column handler for '" + column_handler[0] + "'")
			
			# This stored procedure already lowers the table name and column name
			# so no need to change case when invoking 
			writer.executeStoredProc(
				"cm_insert_update_cm_app_col", 
				[
					"'" + application_name + "'",
					"'" + table_name + "'",
					filter_id,
					"'" + column_name + "'",
					"'" + column_handler_name + "'",
					user_param, # Already quoted
				])
			
	#--------------------------------------------------------------------------
	# Utility method to call the appropriate methods on each of the registered
	# SqlWriter instances to generate the appropriate SQL for registering a
	# custom class with Configuration Migrator.
	def registerCustomClass(this, datasource_name, category, custom_class_config):
		name = custom_class_config["Name"]
		
		unique_name = category + ":" + name		
		class_name = custom_class_config["ClassName"]
		application_name = custom_class_config["ApplicationName"]
		parameters = custom_class_config["Parameters"]				
		description = custom_class_config["Description"]
		
		# Certain fields in cm_custom_classes are nullable
		if (application_name != None):
			application_name = "'" + str(application_name) + "'"
		else:
			application_name = "NULL"
			
		if (parameters != None):
			parameters = "'" + str(parameters) + "'"
		else:
			parameters = "NULL"
			
		if (description != None):
			description = "'" + str(description) + "'"
		else:
			description = "NULL"
			
		for writer in this.sql_writers[datasource_name]:	  
			writer.write("")
			writer.writeHeaderComment("Registration of custom class: '" + unique_name + "'")
			writer.executeStoredProc(
				"cm_insert_update_cstm_classes", 
				[
					"'" + unique_name + "'", 
					"'" + category + "'", 
					"'" + name + "'", 
					"'" + class_name + "'", 
					application_name, 
					parameters,
					description,
				])
		
		return unique_name

 	#--------------------------------------------------------------------------
	# Utility method to call the appropriate methods on each of the registered
	# SqlWriter instances to generate the appropriate SQL for registering a
	# table with Configuration Migrator.
	def registerTable(this, table_entry):

		table_name = table_entry[0] 
		table_config = table_entry[1]
		
		# Lookup which columns are to be registered and the primary keys for this table
		datasource_name = table_config["DataSource"]
		table_columns = table_config["MonitoredColumns"]
		key_columns = table_config["KeyColumns"]
		primary_key = table_config["KeyConstraint"]
		column_handlers = table_config["ColumnHandlers"]		
		
		row_handler_def = None
		if (table_config.has_key("RowHandlerDef")):
			row_handler_def = table_config["RowHandlerDef"]
		
		if (row_handler_def != None):				
			row_handler = this.registerCustomClass(datasource_name, "CM ROW HANDLER", row_handler_def)
			
		table_primary_keys = string.join(key_columns, ",")
	
		if (primary_key is None):
			key = table_primary_keys
		else:
			key = primary_key
			
     	# Check if the '*' wildcard has been used for column names
		if("*" in table_columns):
     				
			# Deal with the '*' specially by monitoring all columns under the 
			# Config Migrator
			# This stored procedure will call the following Config Migrator
			# Stored Procs:
			# -> cm_insert_update_cm_tbl_def
			# -> cm_insert_update_cm_app_tbl
				
			if (primary_key is None):
				register_proc = "cm_register_tbl_no_pk"
			else:
				register_proc = "cm_register_tbl"
			
			if(key != None):
				key_arg = "'" + key + "'"
			else:
				key_arg = "NULL"				

			for writer in this.sql_writers[datasource_name]:	  
  				writer.write("")
				writer.writeHeaderComment("Registration of table: '" + table_name + "'")
				writer.executeStoredProc(register_proc, ["'" + this.config["ApplicationName"] + "'", "'" + table_name + "'", key_arg])

			# Update the table entry with a row handler, if one has been
			# specified

			if (row_handler_def != None):
				row_handler_filter_id = 0
				if (row_handler_def.has_key("FilterID")):
					row_handler_filter_id = row_handler_def["FilterID"]

				for writer in this.sql_writers[datasource_name]:	  
	  				writer.write("")
					writer.writeComment("Registration of row handler: '" + row_handler + "'")
					writer.executeStoredProc(
						"cm_insert_update_cm_app_tbl", 
						[
							"'" + this.config["ApplicationName"] + "'", 
							"'" + table_name + "'", 
							str(row_handler_filter_id),
							"'" + row_handler + "'", 
							"1"
						])

		else:
			# Insert into the tm_tbl_def table for the Publisher
			
			if (key != None):
  				key_arg = "'" + key + "'"
			else:
  				key_arg = "NULL"

			if (row_handler_def != None):
				row_handler_name = "'" + row_handler + "'"
				row_handler_filter_id = 0
				if (row_handler_def.has_key("FilterID")):
					row_handler_filter_id = row_handler_def["FilterID"]
			else:
				row_handler_name = "NULL"
				row_handler_filter_id = 0
			
			for writer in this.sql_writers[datasource_name]:	  
  				writer.write("")
				writer.writeHeaderComment("Registration of table: '" + table_name + "'")
				writer.executeStoredProc(
					"cm_register_filtered_tbl", 
					[
						"'" + this.config["ApplicationName"] + "'", 
						"'" + table_name + "'", 
						key_arg, 
						"'" + string.join(table_columns,",") + "'", 
						str(row_handler_filter_id), 
						row_handler_name,
					])

		# Register the column handlers for each of the columns specified in the Config Migrator
		# configuration
		for column_handler in column_handlers:
			this.registerColumnHandler(table_name, column_handler, datasource_name)

#-----------------------------------------------------------------------------

#=============================================================================
#
# This class describes an exception that should be raised when an 
# "abstract" method is called on a base class.
# 	
#=============================================================================

class AbstractMethod(Exception):

	#---------------------------------------------------------------------------

	def __init__(this, object, method):
		Exception.__init__(this)
		this.object = object
		this.method = method

	#---------------------------------------------------------------------------

	def __str__(this):
		return "Unimplemented abstract method called: " + this.object.__class__.__name__+"."+this.method+"()"


#-----------------------------------------------------------------------------

#=============================================================================
#
# This is the abstract base class for SQLWriters used by the 
# ConfigurationMigratorBuilder.
# 	
#=============================================================================

class SQLWriter:
	
  #---------------------------------------------------------------------------

	def __init__(this, filename):
		this.sh = Shell.Shell()
		this.filename = this.sh.absPath(filename)
		this.file = open(this.filename, "w+")

 	#--------------------------------------------------------------------------

	def write(this, line):
		this.file.write(line + "\n")

 	#--------------------------------------------------------------------------

	def close(this):
		this.file.close()

 	#--------------------------------------------------------------------------

	def writeHeaderComment(this, comment = None):

		if comment is None:
			return

 		this.write("-" * 80)
 		this.writeComment(comment)
		this.write("-" * 80)

 	#--------------------------------------------------------------------------
	
	def writeComment(this, comment=None):

		if comment is None:
			return

 		this.write("-- " + comment)

 	#--------------------------------------------------------------------------

	def executeStoredProc(this, name, args=[]):
		raise AbstractMethod(this, "executeStoredProc")

 	#--------------------------------------------------------------------------

	def executeInsertStmt(this, table, columns=[], values=[]):
		this.write("INSERT INTO " + table + " (" + string.join(columns,",") + ") VALUES (" + string.join(values,",") + ")")

#-----------------------------------------------------------------------------

#=============================================================================
#
# This class is an extension of SQLWriter which is responsible for producing
# TSQL compatible SQL.
# 	
#=============================================================================

class TSQLWriter(SQLWriter):

 	#--------------------------------------------------------------------------

	def __init__(this, filename):
		SQLWriter.__init__(this, filename)

 	#--------------------------------------------------------------------------

	def executeStoredProc(this, name, args=[]):
		this.write("EXEC " + name + " " + string.join(args, ","))

#-----------------------------------------------------------------------------

#=============================================================================
#
# This class is an extension of SQLWriter which is responsible for producing
# DB2 compatible SQL.
# 	
#=============================================================================

class DB2SQLWriter(SQLWriter):

 	#--------------------------------------------------------------------------

	def __init__(this, filename):
		SQLWriter.__init__(this, filename)

 	#--------------------------------------------------------------------------

	def executeStoredProc(this, name, args=[]):
		this.write("CALL " + string.upper(name) + " (" + (string.join(args, ",")) + ");")

 	#--------------------------------------------------------------------------

	def executeInsertStmt(this, table, columns=[], values=[]):
		this.write("INSERT INTO " + table + " (" + string.join(columns,",") + ") VALUES (" + string.join(values,",") + ");")

 	#--------------------------------------------------------------------------

	def close(this):
		this.file.close()
		this.sh.convertEOLToPOSIX(this.filename, this.filename + '_temp')
		this.sh.delFile(this.filename)
		this.sh.moveFile(this.filename + '_temp', this.filename)

