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

import TSQLParserTools
import TSQLLexer
import SQLServerObjects
import SQLDoc
import string,sys
import types
import traceback
import os

W_GENERIC 		= "W_GENERIC"
W_PORTABILITY	= "W_PORTABILITY"
W_ACCEPTED_PORTABILITY	= "W_ACCEPTED_PORTABILITY"
W_BEST_PRACTISE = "W_BEST_PRACTISE"
W_ACCEPTED_BEST_PRACTISE	= "W_ACCEPTED_BEST_PRACTISE"

TSQL_RIGHTS 		= ["SELECT","DELETE","INSERT","UPDATE","EXECUTE"]

TSQL_VARTYPES 		= \
	{
		"VARCHAR"		:	[1,1], 
		"CHAR"			:	[1,1], 
		"NUMERIC"		:	[1,2], 
		"DECIMAL"		:	[1,2], 
		"VARBINARY"		:	[1,1], 
		"BINARY"			:	[1,1], 
		"NCHAR"			:	[1,1], 
		"NVARCHAR"		:	[1,1]
	}

NONPORTABLE_TSQL_VARTYPES 		= \
	{
		"NCHAR"			:	[1,1], 
		"NVARCHAR"		:	[1,1]
	}

# Used when we need to quickly check if the next token is a statement or not
TSQL_STATEMENTS	= \
	[
		"AS",
		"SET",
		"INSERT", 
		"UPDATE", 
		"DELETE", 
		"SELECT", 
		"FETCH", 
		"BEGIN", 
		"RETURN",
		"IF",
		"WHILE", 
		"OPEN",
		"CLOSE",
		"GO",
		"EXEC",
		"EXECUTE",
		"DECLARE",
		"ELSE",
		"CREATE",
		"DROP",
		"COMMIT",
		"END"					# Might follow COMMIT TRANSACTION
	]
	
# These statements are allowed as standalone statements. If they're found
# then we construct a 'global' SQLBlock around them if required. This is
# essentially to support data scripts.
TSQL_ALLOWED_INDEPENDENT_STATEMENTS	= \
	[
		"DECLARE",
		"SET",
		"SELECT",
		"INSERT",
		"UPDATE",
		"DELETE",
		"EXEC",
		"EXECUTE",
		"IF"
	]
	
QUALIFY_FUNCTION = "QUALIFY"

OBJECT_TYPE_TABLE				= "TABLE"
OBJECT_TYPE_PROC_PARAM		= "PROCEDURE_PARAMETER"
OBJECT_TYPE_FUNC_PARAM		= "FUNCTION_PARAMETER"
OBJECT_TYPE_FUNC_RET			= "FUNCTION_RETURN"
OBJECT_TYPE_SCALAR_EXPR		= "SCALAR_EXPRESSION"
OBJECT_TYPE_VARIABLE			= "VARIABLE"

###############################################################################

class Warning:
	#---------------------------------------------------------------------------
	def __init__ (this, w_class, msg, pos, filename):
		this.w_class = w_class
		this.msg = msg
		this.pos = pos
		this.filename = filename

	#---------------------------------------------------------------------------
	def appliesToSQLServer(this):
		return (this.w_class == W_GENERIC) or (this.w_class == W_BEST_PRACTISE) or (this.w_class == W_ACCEPTED_BEST_PRACTISE)
	
	#---------------------------------------------------------------------------
	def isAcceptedPortabilityWarning(this):
		return(this.w_class == W_ACCEPTED_PORTABILITY)

	#---------------------------------------------------------------------------
	def isAcceptedBestPractiseWarning(this):
		return(this.w_class == W_ACCEPTED_BEST_PRACTISE)

	#---------------------------------------------------------------------------
	def __str__ (this):
		if(this.w_class == W_PORTABILITY):
			s = "PORTABILITY WARNING: "
		elif(this.w_class == W_BEST_PRACTISE):
			s = "BEST PRACTISE WARNING: "
		elif(this.w_class == W_ACCEPTED_PORTABILITY):
			s = "ACCEPTED PORTABILITY WARNING: "
		elif(this.w_class == W_ACCEPTED_BEST_PRACTISE):
			s = "ACCEPTED BEST PRACTISE WARNING: "
		else:
			s = "WARNING: "	
		s = s + this.msg
		if (this.pos is not None):
			s = s + " At: "+this.pos
		if (this.filename is not None):
			s = s + " File: "+this.filename
		return s

###############################################################################

class TSQLParser:
	KNOWN_PROCS_MAP = \
			{
				"PDP_SLEEP"	: None,
				"PDP_IS_LIKE" : None,
			}
			
	OBJ_PROCEDURES 			= "Procedures"
	OBJ_FUNCTIONS 				= "Functions"
	OBJ_ANONYMOUS_BLOCKS 	= "Anonymous blocks"
	OBJ_TRIGGERS				= "Triggers"
	OBJ_TABLES					= "Tables"
	OBJ_VIEWS					= "Views"

	#---------------------------------------------------------------------------
	def __init__ (this, datasource=None):
		this.reset(datasource)
	
		this.trust_exec_imm_stmts = False
		this.suppress_portability_warnings = False
		this.suppress_accepted_portability_warnings = False	
		this.suppress_accepted_best_practise_warnings = False	

		this.known_tables = {}
		this.known_views = {}
		this.known_procs = {}
		this.known_triggers = {}
		this.known_funcs = {}    # populated but not used for anything yet
		this.known_temp_tables = {}

	#---------------------------------------------------------------------------
	def reset(this, datasource = None):
		this.current_file = None
		this.custom_tablespace_name = None

		this.object_map = {}

		# Running list of objects we encounter in the order we encounter
		# them in
		this.tables = []
		this.views = []
		this.procs = []
		this.funcs = []
		this.triggers = []
		this.indep_stmts = []

		this.warnings = []
		
		# Map for tracking known constraints so we can flag duplicates
		this.constraints = {}
		
		# List of EXEC statements that we need to resolve (this means
		# looking up the procedure referenced and checking for returned
		# resultsets). We do this last so we can sort based on dependencies
		# and deal properly with procs declared in multiple files or out
		# of order. We also keep a running list of IF blocks that need
		# to be checked to ensure their resultset counts are constant
		# across the statement. We can't validate them until we've resolved
		# all EXEC statements. We also track a list of procs so we can
		# defer similar validation. These all go into a single queue.
		this.resolution_queue = []
		
		this.result_set_map = TSQLParser.KNOWN_PROCS_MAP
		
		this.last_sql_doc = None
		
		this.setDatasource(datasource)
			
	#---------------------------------------------------------------------------
	# Programmatic interface.
	#---------------------------------------------------------------------------
	
	#---------------------------------------------------------------------------
	# Sets the datasource for all objects generated using this parser
	def setDatasource(this, datasource):
		SQLServerObjects.setDatasource(datasource)
		
	#---------------------------------------------------------------------------
	# Returns the datasource for all objects generated using this parser
	def getDatasource(this):
		return SQLServerObjects.getDatasource()
	
	#---------------------------------------------------------------------------
	# Forces the ID range used to tag object definitions to start with the
	# given initial value
	def setInitialObjectID(this, init_id):
		SQLServerObjects.SQLObjectWithID.initObjectID(init_id)

	#---------------------------------------------------------------------------
	# Control whether or not the conversion process should target the Database
	# Upgrade Framework or generate raw SQL statements. This primarily influences
	# whether ALTER TABLE/CREATE INDEX/CREATE STATISTICS statements are generated
	# as such or as calls to the DBUF.
	def setTargetUpgradeFramework(this, on):
		SQLServerObjects.SQLObjectWithID.setGlobalTargetUpgradeFramework(on)

	#---------------------------------------------------------------------------
	# Indicate that we trust EXEC statements that operate on string parameters
	# to have been checked for platform independence.
	def setTrustExecuteImmediateStatements(this, on):
		this.trust_exec_imm_stmts = on

	#---------------------------------------------------------------------------
	# DEPRECATED: use setSupressPortabilityWarnings(on)
	# This is used when building a SQL Server only project
	# We should suppress portability warnings that apply to other platforms.
	def setSuppressSQLServerWarnings(this, on):
		this.setSuppressPortabilityWarnings(on)
		
	#---------------------------------------------------------------------------
	# This is used when building a SQL Server only project
	# We should suppress portability warnings that apply to other platforms.
	def setSuppressPortabilityWarnings(this, on):
		this.suppress_portability_warnings = on

	#---------------------------------------------------------------------------
	# Indicate that we should only report portability warnings that 
	# have not been accepted. Portability warnings are accepted by adding the 
	# comment  -- [ACCEPT PORTABILITY WARNING] to a statement.
	def setSuppressAcceptedPortabilityWarnings(this, on):
		this.suppress_accepted_portability_warnings = on

	#---------------------------------------------------------------------------
	# Indicate that we should only report best practise warnings that 
	# have not been accepted. Best practise warnings are accepted by adding the 
	# comment  -- [ACCEPT BEST PRACTISE WARNING] to a statement.
	def setSuppressAcceptedBestPractiseWarnings(this, on):
		this.suppress_accepted_best_practise_warnings = on

	#---------------------------------------------------------------------------
	# Set the custom tablespace into which all tables will be installed on
	# DB2LUW.
	def setCustomTableSpaceName(this, tablespace_name):
		this.custom_tablespace_name = tablespace_name
	
	#---------------------------------------------------------------------------
	# Overridable methods.
	#---------------------------------------------------------------------------
	
	#---------------------------------------------------------------------------
	# Provides sub-classes with a mechanism for registering user defined
	# or 'known' procedures.
	#
	# This method expects a map structured as follows:
	#		<proc name>		-->		None/<numeric value>
	# where <numeric value> indicates the number of distinct resultsets returned
	# by <proc name>. <proc name> is case insensitive and keys should be stored
	# in uppercase. The value None may be used to indicate that the proc is known
	# not to return resultsets.
	#
	# This is used when resolving procedure calls to determine if additional 
	# reference cursor parameters need to be declared and pass in, and to determine
	# if the calling routine will return a resultset. This map is intended to
	# provide 'well known' routines. To declare additional procs specific to a
	# set of routines you may pass in a map when instantiating this class. Typically
	# only SDKs will extend this class.
	#
	# The contents of the procs parameter is combined with procs that are
	# already known. Entries in the procs parameter take precedence.
	def registerUserDefinedProcedures(this, procs):
		this.result_set_map = this.getProcToResultSetMap()
		for key in procs.keys():
			this.result_set_map[string.upper(key)] = procs[key]

	#---------------------------------------------------------------------------
	# Provides sub-classes with a mechanism for registering user defined
	# or 'known' functions.
	#
	# This method expects a map structured as follows:
	#		<func name>		-->		[min_args,expr_type,tsql_prefix]
	# where:
	#	<min_args>    indicates the minimum number of arguments required 
	#                (the parser will enforce this)
	#	<expr_type>   indicates the return type of the expression
	#                (see the EXPRESSION_* constants in SQLServerObjects)
	#	<tsql_prefix> is the prefix to use when generating TSQL. This is 
	#                either "" or "dbo."
	# <func name> is case insensitive and keys should be stored in uppercase. 
	#
	# This is used when functions are used in expressions and the type and parameter
	# information is required to parse the expression. This map is intended to
	# provide 'well known' functions or user-defined functions that are not present
	# in any local 'compilation units'. Typically only SDKs will extend this class.
	#
	# The contents of the funcs parameter is combined with functions that are
	# already known. Entries in the funcs parameter take precedence.
	def registerUserDefinedFunctions(this, funcs):
		for key in funcs.keys():
			func_params = funcs[key]
			key_upper = string.upper(key)
			#if( SQLServerObjects.FunctionOperand.VALID_NAMES.has_key(key_upper) ):
			#	raise "Function with name " + key_upper + " already exists! Call your function something else"
			#else:
			SQLServerObjects.FunctionOperand.VALID_NAMES[key_upper] = func_params
			SQLServerObjects.FunctionOperand.DIRECT_MAPPINGS_TO_ORACLE[key_upper] = key_upper		
			SQLServerObjects.FunctionOperand.DIRECT_MAPPINGS_TO_DB2[key_upper] = key_upper		

	#---------------------------------------------------------------------------
	# Provides sub-classes with a mechanism for registering out of scope 
	# temporary tables
	def registerTempTables(this, temp_table_files):
		for filename in temp_table_files:
			object_map = this.parseSQLFile(filename)
				
		for table in object_map[TSQLParser.OBJ_TABLES]:
			table_name_upper = string.upper(table.getName())
			if (this.known_temp_tables.has_key(table_name_upper)):
				raise "Temp table definition with name " + table_name_upper + " already exists! Call your temp table something else"
			else:
				this.known_temp_tables[table_name_upper] = table
			
		# need to clear the temp tables from the stored lists/dicts	
		this.known_tables = {}	
		this.tables = []

	#---------------------------------------------------------------------------
	# Utility methods.
	#---------------------------------------------------------------------------

	#---------------------------------------------------------------------------
	#
	def getProcToResultSetMap(this):
		return this.result_set_map

	#---------------------------------------------------------------------------
	#
	# We first check if we've parsed the called routine. It may have been
	# declared along with the current routine.
	#
	# Returns None if we can't determine anything about the proc, or the
	# number of resultsets the proc is known to return
	#
	def getProcResultSetCount(this, proc_name):
		proc_name_upper = string.upper(proc_name)
		if (this.known_procs.has_key(proc_name_upper)):
			#
			# We've parsed this proc already.
			#
			proc = this.known_procs[proc_name_upper]
			(rs_min,rs_max) = proc.getResultSetRange()
			range_str = repr(rs_min) + ".." + str(rs_max)
			if (rs_min != rs_max):
				this.addWarning(W_PORTABILITY, None, "Procedure "+proc.getProcName()+" may return variable number of resultsets (range ["+range_str+"])")
			
			# Default to the maximum number of resultsets so that finalize()
			# makes space for enough resultset variables
			return rs_max
			
		rs_map = this.getProcToResultSetMap()
		if (rs_map.has_key(proc_name_upper)):
			#
			# We've got information about this proc's resultsets
			#
			if (rs_map[proc_name_upper] is None):
				return 0
			else:
				return rs_map[proc_name_upper]
		
		# We know nothing about this proc
		return None
		
	#---------------------------------------------------------------------------
	#
	# We first check if we've parsed the called function. It may have been
	# declared along with the current routine.
	#
	# Returns None if we can't determine anything about the proc, or the
	# number of resultsets the proc is known to return
	#
	def getFunctionReturnType(this, func_name):
		func_name_upper = string.upper(func_name)
		if (this.known_funcs.has_key(func_name_upper)):
			#
			# We've parsed this function already.
			#
			return this.known_funcs[func_name_upper].getType()
			
		# Known built in functions
		if (SQLServerObjects.FunctionOperand.VALID_NAMES.has_key(func_name)):
			return SQLServerObjects.FunctionOperand.VALID_NAMES[func_name][1]
		
		# We know nothing about this proc
		return None
		

	#---------------------------------------------------------------------------
	def readUntil(this, tokens, search_token):
		while (1):
			(token, token_upper) = tokens.getNextToken()

			if (token == None):
				this.die("Unexpected EOF, expecting '"+search_token+"'")

			if (token == search_token) or (token == None):
				break
		
	#---------------------------------------------------------------------------
	# Strip off a trailing semi-colon if one exists
	def stripStatementTerminator(this, s):
		if (s[-1] == ";"):
			return s[0:-1]
		return s

	#---------------------------------------------------------------------------
	# Destructive. WE MUST DO BETTER THAN THIS
	def swallowComments(this, tokens):
		(token, token_upper) = this.peekNextToken(tokens)
		while (tokens.isComment(token_upper)):
			if (string.find(token_upper, "{MARKUP}") != -1):
				break
			this.getNextTokenNotEOF(tokens)
			(token, token_upper) = this.peekNextToken(tokens)

	#---------------------------------------------------------------------------
	# Non-destructive
	def peekNextToken(this, tokens, look_ahead=1):
		return tokens.peekNextToken(look_ahead)

	#---------------------------------------------------------------------------
	# Destructive
	def getNextTokenNotEOF(this, tokens, swallow_comments=False):
		if (swallow_comments):
			this.swallowComments(tokens)
		
		(token, token_upper) = tokens.getNextToken()
		if (token == None):
			this.die("Unexpected EOF at "+tokens.getPosition())

		return (token, token_upper)

	#---------------------------------------------------------------------------
	# Destructive
	def assertNextTokenEquals(this, tokens, expected, errmsg=None):
		(token, token_upper) = this.getNextTokenNotEOF(tokens)

		if (token_upper != expected):
			if (errmsg is None):
				this.die("Expected token {"+expected+"} but found {"+token+"} at "+tokens.getPosition())
			else:
				this.die(errmsg+" at "+tokens.getPosition())

	#---------------------------------------------------------------------------
	# Non-destructive
	def assertNextTokenIsInt(this, tokens):
		(token, token_upper) = this.peekNextToken(tokens)
		try:
			int(token)
		except:
			this.die("Expected integer, but found '"+str(token)+"' at "+tokens.getPosition())

	#---------------------------------------------------------------------------
	# Non-destructive
	def assertNextTokenIsVariable(this, tokens):
		(token, token_upper) = this.peekNextToken(tokens)
		if (token[0] != '@'): 
			this.die("Expected variable, but found '"+str(token)+"' at "+tokens.getPosition())

	#---------------------------------------------------------------------------
	def die(this, msg):
		sys.stderr.write(msg+"\n")
		sys.stderr.write(this.current_file+"\n")
		sys.exit(1)
		
	#---------------------------------------------------------------------------
	def addWarning(this, warning_class, tokens, msg):
		if (tokens is not None):
			if (warning_class == W_PORTABILITY):
				(token, token_upper) = this.peekNextToken(tokens)
				if ( (token is not None and str.find(token,'[ACCEPT PORTABILITY WARNING]') <> -1) or
				 	str.find(tokens.getPosition(), '[ACCEPT PORTABILITY WARNING]') <> -1):
					this.warnings.append(Warning(W_ACCEPTED_PORTABILITY, msg, tokens.getPosition(), this.current_file))
				else:
					this.warnings.append(Warning(warning_class, msg, tokens.getPosition(), this.current_file))
			elif (warning_class == W_BEST_PRACTISE):
				this.handleBestPractiseWarning(warning_class, tokens, msg)	
			else:
				this.warnings.append(Warning(warning_class, msg, tokens.getPosition(), this.current_file))
		else:
			this.warnings.append(Warning(warning_class, msg, None, this.current_file))

	#---------------------------------------------------------------------------
	def handleBestPractiseWarning(this, warning_class, tokens, msg):
		(token, token_upper) = this.peekNextToken(tokens)
		suppress_warning = False

		# next token contains [ACCEPT BEST PRACTISE WARNING]
		if ( (token is not None and str.find(token_upper,'[ACCEPT BEST PRACTISE WARNING]') <> -1) or
		str.find(tokens.getPosition(), '[ACCEPT BEST PRACTISE WARNING]') <> -1):
			suppress_warning = True
		# Special case: PDF_GET_IDENTITY(var) -- [ACCEPT BEST PRACTISE WARNING]
		elif (token_upper == 'PDF_GET_IDENTITY'):
			(token2, token_upper2) = this.peekNextToken(tokens, 5)
			if ( (token2 is not None and str.find(token_upper2,'[ACCEPT BEST PRACTISE WARNING]') <> -1) ): 
				suppress_warning = True
			else:
				suppress_warning = False
		else:
			suppress_warning = False

		if (suppress_warning):	
			this.warnings.append(Warning(W_ACCEPTED_BEST_PRACTISE, msg, tokens.getPosition(), this.current_file))
		else:
			this.warnings.append(Warning(warning_class, msg, tokens.getPosition(), this.current_file))

	#---------------------------------------------------------------------------
	def getWarnings(this):
		
		# Filter the list of warnings
		filtered = []
		count_portability = 0
		count_best_practise = 0
		for warning in this.warnings:
			# if we are SQLServer only application then don't report cross platform warnings
			if (this.suppress_portability_warnings and not warning.appliesToSQLServer()):
				pass
			elif (this.suppress_accepted_portability_warnings and warning.isAcceptedPortabilityWarning()):
				count_portability = count_portability + 1
			elif (this.suppress_accepted_best_practise_warnings and warning.isAcceptedBestPractiseWarning()):
				count_best_practise = count_best_practise + 1
			else:
				filtered.append(warning)

		if (count_portability > 0):
			warnings = "Warnings"
			if (count_portability == 1):
				warnings = "Warning"
			filtered.append(Warning(W_GENERIC, str(count_portability) + " Portability " + warnings + " accepted.", None, None))
		if (count_best_practise > 0):
			warnings = "Warnings"
			if (count_best_practise == 1):
				warnings = "Warning"
			filtered.append(Warning(W_GENERIC, str(count_best_practise) + " Best Practise " + warnings + " accepted.", None, None))

		return filtered

	#---------------------------------------------------------------------------
	# strip the dbo prefix from the function name if it has one
	def stripFunctionNamePrefix(this, function_name ):
		tokens = string.split(function_name, ".")
		if( tokens[0] == "DBO" ): 
			return tokens[1]
		else:
			return function_name
			
	#---------------------------------------------------------------------------
	# Returns True if the indicated function can be passed literal NULL parameters
	def functionAllowsLiteralNULLParameters(this, fn_name):
		if (fn_name == "CAST"):
			return True
		#CONVERT gets converted to CAST on DB2400/DB2LUW/PLSQL and so can also 
		#accept a NULL parameter
		if (fn_name == "CONVERT"):
			return True
		return False

	#---------------------------------------------------------------------------
	# Checks the given identifier and issues warnings as appropriate
	# if they're non-portable
	def checkIdentifier(this, tokens, identifier, type):
		err = TSQLParserTools.CheckIdentifierLegality(identifier, type)
		
		if (type == TSQLParserTools.ID_TYPE_CONSTRAINT):
			# Record constraints and check for duplicates
			if (this.constraints.has_key(identifier.upper())):
				this.addWarning(W_GENERIC, tokens, "Duplicate constraint name: '"+identifier+"'")
			else:
				this.constraints[identifier.upper()] = True
		
		# Check for SQL generated by SQL Server Enterprise Manager
		if (identifier[0] == "[" and identifier[-1] == "]"):
			this.die("Enterprise Manager generated SQL is not supported (identifier '"+identifier+"') at "+tokens.getPosition())
		
		if (TSQLParserTools.ERR_QUOTED in err):
			this.addWarning(W_PORTABILITY, tokens, "Identifier '"+identifier+"' is quoted and will be case sensitive")
		if (TSQLParserTools.ERR_RESERVED_ORACLE in err):
			this.addWarning(W_PORTABILITY, tokens, "Identifier '"+identifier+"' is an Oracle reserved word")
		if (TSQLParserTools.ERR_RESERVED_DB2 in err):
			this.addWarning(W_PORTABILITY, tokens, "Identifier '"+identifier+"' is a DB2 reserved word")
		if (TSQLParserTools.ERR_TOO_LONG in err):
			this.addWarning(W_PORTABILITY, tokens, "Identifier '"+identifier+"' ("+type+") is longer than "+str(TSQLParserTools.IDENTIFIER_LIMITS[type])+" characters")
		if (TSQLParserTools.ERR_INVALID_USERNAME in err):
			this.addWarning(W_GENERIC, tokens, "Identifier '" + identifier + "' (" + type + ") is not a supported username.")
		if (TSQLParserTools.ERR_UPOSTAPP_NOT_ALLOWED in err):
			this.addWarning(W_GENERIC, tokens, "The UPOSTAPP user is not valid in GRANT statements, use the POSTAPP role instead.")
			
		if (type in [TSQLParserTools.ID_TYPE_FUNC, TSQLParserTools.ID_TYPE_PROC, TSQLParserTools.ID_TYPE_VIEW, TSQLParserTools.ID_TYPE_TABLE]):
			if (identifier.upper() == QUALIFY_FUNCTION):
				this.addWarning(W_PORTABILITY, tokens, "Identifier '"+identifier+"' may not be named '"+QUALIFY_FUNCTION+"'")
			
	#---------------------------------------------------------------------------
	# Checks the given columns are non nullable and therefore acceptable within the
	# given constraint type (for DB2)
	def checkColumnsNonNullable(this, tokens, table, column_names, constraint_type):
		for col_name in column_names:
			col = table.getColumn(string.upper(col_name))
			if (col.isNullable()):
				# DB2 doesn't allow nullable columns as part of a unique constraint or primary key
				this.addWarning(W_PORTABILITY, tokens, "Column "+table.getName()+"."+col.getName()+" is NULLABLE and may not be part of a constraint of type: "+constraint_type)

	#---------------------------------------------------------------------------
	# Parsing methods.
	#---------------------------------------------------------------------------

	def parseSQLType(this, tokens, object_type):
		(column_type, column_type_upper) = this.getNextTokenNotEOF(tokens, swallow_comments=True)
		column_type = this.stripStatementTerminator(column_type)
		column_type_upper = this.stripStatementTerminator(column_type_upper)

		column_size = None

		if(NONPORTABLE_TSQL_VARTYPES.has_key(column_type_upper)):
			  this.addWarning(W_PORTABILITY, tokens, "Column type [" + column_type_upper +"] requires a double byte (Unicode) DB2 database which is currently not supported. Recommendation: Consider using a VARCHAR or VARBINARY datatype to meet your requirements.")

		if ((object_type == OBJECT_TYPE_TABLE) and (column_type_upper == "TEXT")):
			this.addWarning(W_BEST_PRACTISE, tokens, "When supporting SQL Server 2005 (or later) and DB2 9.7 (or later), consider using VARCHAR(MAX) instead of TEXT for better performance..")
			  
		if(TSQL_VARTYPES.has_key(column_type_upper)):
			column_size = []
			(min_count,max_count) = TSQL_VARTYPES[column_type_upper]
			this.assertNextTokenEquals(tokens, "(", "Missing size specifier for data type '"+column_type_upper+"'")

			# First we get the mandatory size specifiers
			count = min_count			
			
			# Special-case processing for VARCHAR(MAX)
			if (column_type_upper == "VARCHAR"):
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper == "MAX"):
					# Currently VARCHAR(MAX) only supported for in table column definitions
					if (object_type == OBJECT_TYPE_TABLE):
						# Must consume both "MAX" and ")"
						this.getNextTokenNotEOF(tokens)
						this.getNextTokenNotEOF(tokens)
						return (SQLServerObjects.DATA_TYPE_VARCHARMAX, None)
					else:
						this.die("The datatype VARCHAR(MAX) is not supported for %s definitions." % object_type)
					
			while(count > 0):
				this.assertNextTokenIsInt(tokens)
				(size_str, size_str_upper) = this.getNextTokenNotEOF(tokens)
				column_size.append(int(size_str))
				count = count - 1
				if(count > 0):
					this.assertNextTokenEquals(tokens, ",")
					
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.assertNextTokenEquals(tokens, ",")
				# There are additional (optional) size specifiers
				count = max_count-min_count
				while(count > 0):
					this.assertNextTokenIsInt(tokens)
					(size_str, size_str_upper) = this.getNextTokenNotEOF(tokens)
					column_size.append(int(size_str))
					count = count - 1
					
					(token, token_upper) = this.peekNextToken(tokens)
					if (token_upper == ")"):
						# We're done here
						break
					
					if(count > 0):
						this.assertNextTokenEquals(tokens, ",")
					
			# Now the list must come to an end since we've consumed the
			# maximum number of specifiers
			this.assertNextTokenEquals(tokens, ")")

		return (column_type_upper,column_size)

	#---------------------------------------------------------------------------
	# '<column_name> <column_type> [IDENTITY[(START[,END])] [NULL|NOT NULL]
	def parseTableColumn(this, table, tokens):
		def_expr = None
		(column_name, column_name_upper) = this.getNextTokenNotEOF(tokens, swallow_comments=True)
		
		# Check for a standalone inline constraint
		#CONSTRAINT pk_ctfs_configuration PRIMARY KEY NONCLUSTERED (store_type, parameter_name)
		if (column_name_upper == "CONSTRAINT"):
			(constraint_name, constraint_name_upper) = this.getNextTokenNotEOF(tokens, swallow_comments=True)
			this.checkIdentifier(tokens, constraint_name, TSQLParserTools.ID_TYPE_CONSTRAINT)
			
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			if (token_upper == "PRIMARY"):
				this.assertNextTokenEquals(tokens,"KEY")

				(pkclustered, pkclustered_upper) = this.peekNextToken(tokens)
				clustered = -1
				if (pkclustered_upper == "NONCLUSTERED"):
					clustered = 0
					this.getNextTokenNotEOF(tokens)
				elif (pkclustered_upper == "CLUSTERED"):
					clustered = 1
					this.getNextTokenNotEOF(tokens)
				else:
					clustered = 1
					
				cols = this.parseConstraintColumns(tokens)

				for col in cols:
					column = table.getColumn(col)
					if (column is None):
						this.die("Unrecognized column '"+token+"' specified in primary key definition at "+tokens.getPosition())
					elif (column.isNullable()):
						this.addWarning(W_PORTABILITY, tokens, "Column "+table.getName()+"."+column.getName()+" is NULLABLE and may not be used in a primary key")

				table.setPrimaryKeyConstraint(constraint_name, cols, clustered)
			elif (token_upper == "FOREIGN"):
				this.assertNextTokenEquals(tokens,"KEY")

				local_cols = this.parseConstraintColumns(tokens)
				
				for col in cols:
					column = table.getColumn(col)
					if (column is None):
						this.die("Unrecognized column '"+token+"' specified in foreign key definition at "+tokens.getPosition())
				
				this.assertNextTokenEquals(tokens, "REFERENCES")
				(ref_table, ref_table_upper) = this.getNextTokenNotEOF(tokens)
				ref_cols = this.parseConstraintColumns(tokens)
				on_delete_cascade = this.parseOnDeleteCascade(tokens)
				table.addForeignKeyConstraint(constraint_name, local_cols, ref_table, ref_cols, on_delete_cascade)
			elif (token_upper == "UNIQUE"):
				(uqclustered, uqclustered_upper) = this.peekNextToken(tokens)
				clustered = -1
				if (uqclustered_upper == "NONCLUSTERED"):
					this.assertNextTokenEquals(tokens, "NONCLUSTERED")
					clustered = 0
				elif (uqclustered_upper == "CLUSTERED"):
					this.assertNextTokenEquals(tokens, "CLUSTERED")
					clustered = 1
				else:
					# Default to CLUSTERED
					clustered = 0

				constraint_cols = this.parseConstraintColumns(tokens)
				this.checkIdentifier(tokens, constraint_name, TSQLParserTools.ID_TYPE_CONSTRAINT)
				this.checkColumnsNonNullable(tokens, table, constraint_cols, "UNIQUENESS")
				table.addUniquenessConstraint(constraint_name, clustered, constraint_cols)
			else:
				this.die("Unrecognized constraint type '"+token+"' at "+tokens.getPosition())
			
			return None
		
		this.checkIdentifier(tokens, column_name, TSQLParserTools.ID_TYPE_COLUMN)
		
#		print "column_name",column_name
		(column_type,column_size) = this.parseSQLType(tokens, OBJECT_TYPE_TABLE)

		column = SQLServerObjects.Column(column_name, column_type, column_size)

		# handle potential DEFAULT/IDENTITY declaration
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "DEFAULT"):
			this.assertNextTokenEquals(tokens,"DEFAULT")
			def_expr = this.parseScalarExpression(tokens, None)
		elif (token_upper == "IDENTITY"):
			this.assertNextTokenEquals(tokens,"IDENTITY")
			(token, token_upper) = this.peekNextToken(tokens)
			if token_upper == "(":
				this.getNextTokenNotEOF(tokens)
				this.assertNextTokenIsInt(tokens)
				(start, start_upper) = this.getNextTokenNotEOF(tokens)
				
				if (int(start) < 0):
					this.addWarning(W_GENERIC, tokens, "START value for identity column '"+column_name+"' must be >= 0, forcing to 0")
				
				this.assertNextTokenEquals(tokens,",")
				this.assertNextTokenIsInt(tokens)
				(step, step_upper) = this.getNextTokenNotEOF(tokens)
				this.assertNextTokenEquals(tokens,")")
				column.setIdentity(start, step)
			else:
				column.setIdentity()

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "NOT"):
			this.assertNextTokenEquals(tokens,"NOT")
			this.assertNextTokenEquals(tokens,"NULL")
			column.setNullable(0)
		elif (token_upper == "NULL"):
			this.assertNextTokenEquals(tokens,"NULL")
			column.setNullable(1)
		else:
			column.setNullable(1)
			
		# Handle any markup after the column definition
		(token, token_upper) = this.peekNextToken(tokens)
		has_markup = tokens.isComment(token)
		if (not has_markup and token == "," ):		
			(token, token_upper) = this.peekNextToken(tokens, 2)
			has_markup = tokens.isComment(token)
		
		if has_markup:
			# Handle the markup for CLOB INLINE length on VARCHAR(MAX) columns
			size_spec = "--[INLINE_LENGTH="
			size_spec_pos = token_upper.find(size_spec)
			# Handle the special case markup for CLOB INLINE length on VARCHAR(MAX) 
			# columns, where a specific variable is used to specify the size. This 
			# is used when creating a table within a stored procedure and the 
			# specified variable has been declared before creating the table.
			var_spec = "--[INLINE_LENGTH_VARIABLE="
			var_spec_pos = token_upper.find(var_spec)
			
			if (size_spec_pos >= 0):
				size_spec_pos_end = token_upper.find("]", size_spec_pos + len(size_spec))
				size_str = token_upper[size_spec_pos + len(size_spec):size_spec_pos_end]
				# Update the size on the column so that the default is not applied
				column.getDataType().setTSQLTypeSize([int(size_str)])
				# Disable PL/SQL size rendering for the column (only CLOB supported)
				column.getDataType().setRenderSize(0)
			
			elif(var_spec_pos >= 0):
				var_spec_pos_end = token_upper.find("]", var_spec_pos + len(var_spec))
				var_str = token_upper[var_spec_pos + len(var_spec):var_spec_pos_end]
				# Update the size of the column with the variable name, so that the 
				# default is not applied.
				column.getDataType().setTSQLTypeSize([("'|| "+var_str+" ||'")])
				# Disable PL/SQL size rendering for the column (only CLOB supported)
				column.getDataType().setRenderSize(0)

		return (column,def_expr)

	#---------------------------------------------------------------------------
	# Check for inline constraint(s) definition after a table column definition
	def parseTableColumnInlineConstraints(this, table, column, tokens):
		this.swallowComments(tokens)
		
		while(True):
			(token, token_upper) = this.peekNextToken(tokens)

			if (token_upper == "IDENTITY"):
				# The SQL Server Books Online don't allow IDENTITY to appear
				# after the NULLABILITY declaration. However, it seems that
				# SQL Server itself accepts this. Catering for this would complicate
				# the parser immensely. Since none of Realtime, Office, PostCard
				# the SSF, or AtmApp needed this, instead of going to the effort
				# of supporting what is clearly a limited case, we flag it
				# and indicate how to correct it.
				this.die("IDENTITY after nullability declaration is not supported (swap them around) at "+tokens.getPosition())

			if (token_upper in (")",",")):			# ')' => end of table, ',' => more column definitions await
				return None
				
			constraint_name = None
			
			# Check for inline constraint definitions
			if (token_upper == "CONSTRAINT"):
				this.assertNextTokenEquals(tokens,"CONSTRAINT")
				(constraint_name, constraint_name_upper) = this.getNextTokenNotEOF(tokens)
				(token, token_upper) = this.peekNextToken(tokens)
				
			if (token_upper == "PRIMARY"):
				this.assertNextTokenEquals(tokens,"PRIMARY")
				this.assertNextTokenEquals(tokens,"KEY")
				
				# PRIMARY KEY
				(pkclustered, pkclustered_upper) = this.peekNextToken(tokens)
				clustered = -1
				if (pkclustered_upper == "NONCLUSTERED"):
					clustered = 0
					this.getNextTokenNotEOF(tokens)
				elif (pkclustered_upper == "CLUSTERED"):
					clustered = 1
					this.getNextTokenNotEOF(tokens)
				else:
					clustered = 1

				if (constraint_name is None):
					constraint_name = "pk_" + table.getName().lower()

				this.checkIdentifier(tokens, constraint_name, TSQLParserTools.ID_TYPE_CONSTRAINT)
				table.setPrimaryKeyConstraint(constraint_name, [column.getName()], clustered)
				if (column.isNullable()):
					this.addWarning(W_PORTABILITY, tokens, "Column "+table.getName()+"."+column.getName()+" is NULLABLE and may not be used in a primary key")
			elif (token_upper == "REFERENCES"):
				this.assertNextTokenEquals(tokens, "REFERENCES")
				(ref_table, ref_table_upper) = this.getNextTokenNotEOF(tokens)
				ref_cols = this.parseConstraintColumns(tokens)

				if (constraint_name is None):
					cn = len(table.getForeignKeyConstraints())+1
					constraint_name = "fk" + str(cn) + "_" + table.getName().lower()

				this.checkIdentifier(tokens, constraint_name, TSQLParserTools.ID_TYPE_CONSTRAINT)
				on_delete_cascade = this.parseOnDeleteCascade(tokens)
				table.addForeignKeyConstraint(constraint_name, [column.getName()], ref_table, ref_cols, on_delete_cascade)
			elif (token_upper == "DEFAULT"):
				this.assertNextTokenEquals(tokens, "DEFAULT")
				def_expr = this.parseScalarExpression(tokens, None)
				table.addDefaultConstraint(None, column.getName(), def_expr)
			elif (token_upper == "CONSTRAINT"):
				continue
			else:
				if (constraint_name is not None):
					this.die("Missing constraint definition for '"+constraint_name+"' at "+tokens.getPosition())
				else:
					this.die("Invalid column definition at "+tokens.getPosition())

	#---------------------------------------------------------------------------
	# Parse a standard table's column definition
	# initial "(" has already been read.  Will read final ")".
	def parseTableColumns(this, table, tokens):
		#table_columns = []
		
		while 1:
			# If an inline table constraint is found then this call will
			# add it to the table and return None
			ret = this.parseTableColumn(table, tokens)
			
			if (ret is not None):
				(column, def_expr) = ret
				table.addColumn(column)
				if (def_expr is not None):
					table.addDefaultConstraint(None, column.getName(), def_expr)
				
				this.parseTableColumnInlineConstraints(table, column, tokens)
			
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			if (token_upper == ")"):
				break
			elif (token_upper == ","):
				(token, token_upper) = this.peekNextToken(tokens)

				if (token_upper == ")"):
					(token, token_upper) = this.getNextTokenNotEOF(tokens)
					break
		
				continue

	#---------------------------------------------------------------------------
	# Parse a standard table definition
	# "CREATE TABLE" has already been read.  Will read final ")".
	def parseCreateTable(this, tokens):
		(token, token_upper) = this.getNextTokenNotEOF(tokens, swallow_comments=True)

		table_name = token
		
		this.checkIdentifier(tokens, table_name, TSQLParserTools.ID_TYPE_TABLE)
		this.assertNextTokenEquals(tokens, "(")

		if( table_name[0] == "#" ):
			if( table_name[1] == "#" ):
				this.die("TSQL Global temporary tables are not supported, you will have to use a permanent table! '" + table_name + "' at " + tokens.getPosition())
			else:
				table = SQLServerObjects.TransactionBasedTemporaryTable(table_name)
		else:
			table = SQLServerObjects.Table(table_name, this.last_sql_doc)
		
		# DB2 allows tables to be installed into named tablespaces. Set this
		# property before table generation
		table.setDB2CustomTablespaceName(this.custom_tablespace_name)
		
		this.parseTableColumns(table, tokens)
		
		# Check the columns reference in the SQLDoc comment (if one exists)
		# are actually members of the table
		if (this.last_sql_doc is not None):
			for doc_col in this.last_sql_doc.getColumns():
				if (table.getColumn(doc_col) is None):
					this.addWarning(W_GENERIC, None, "Column '"+doc_col+"' in SQLDoc comment is not a member of the table '"+table.getName()+"'")	
		
		return table
		
	#---------------------------------------------------------------------------
	# Parse a standard view definition
	# "CREATE VIEW" has already been read.
	def parseCreateView(this, tokens):
		(token, token_upper) = this.getNextTokenNotEOF(tokens, swallow_comments=True)

		view_name = token
			 
		this.checkIdentifier(tokens, view_name, TSQLParserTools.ID_TYPE_VIEW)
		
		this.assertNextTokenEquals(tokens, "AS")
	
		block = SQLServerObjects.AnonymousBlock()
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "("):
			this.assertNextTokenEquals(tokens, "(")
			stmt = this.parseUnionStatement(tokens, block)
		else:
			this.assertNextTokenEquals(tokens, "SELECT")		# Consume the 'SELECT'
			stmt = this.parseSelectStatement(tokens, None)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "UNION"):
			this.assertNextTokenEquals(tokens, "UNION")
			stmt = this.parseUnionStatement(tokens, block, stmt)
		
		view = SQLServerObjects.View(view_name, stmt)

		return view

	#---------------------------------------------------------------------------
	# Parse a scalar expression.
	def parseScalarExpression(this, tokens, block, parsing_unary_operator_value=False, parsing_exec_statement=False):
		expr = SQLServerObjects.ExpressionTree(block)
		
		expecting_operator = 0
		first_item = 1
		last_operator = None
		last_operator_name = None
		
		# Termination occurs when we are expecting an operator and find none
		while(1):
			(token, token_upper) = this.peekNextToken(tokens)
			if (SQLServerObjects.Operator.UNARY_OPERATORS.has_key(token_upper)):
				if (first_item):
					this.getNextTokenNotEOF(tokens)	# Consume the operator
					sub_expr = this.parseScalarExpression(tokens, block, True)
					unary_expr = SQLServerObjects.ExpressionTree(block)
					unary_expr.addOperand(SQLServerObjects.LiteralOperand(""))
					unary_expr.addOperator(SQLServerObjects.Operator(token))
					unary_expr.addExpressionTree(sub_expr)
					expr.addExpressionTree(unary_expr)
					expecting_operator = 1
					first_item = 0
					continue
				else:
					if (expecting_operator == 0):
						# Parse the remainder as a subexpression, since we've found a unary operator mid-expression
						sub_expr = this.parseScalarExpression(tokens, block, True)
						expr.addExpressionTree(sub_expr)
						expecting_operator = 1
						continue
			first_item = 0
			
			this.swallowComments(tokens)
			
			(token, token_upper) = this.peekNextToken(tokens)
			if ((expecting_operator == 0) and (token_upper[-1] == ".")):
				#
				# If the next token is "*" then this is a table.* specification
				#
				(token2, token2_upper) = this.peekNextToken(tokens, 2)
				if (token2_upper == "*"):
					(token, token_upper) = this.getNextTokenNotEOF(tokens)
					(token2, token2_upper) = this.getNextTokenNotEOF(tokens)
					token = token + token2
					token_upper = token_upper + token2_upper
					operand = SQLServerObjects.LiteralOperand(token)
					expr.addOperand(operand)
					expecting_operator = 1

			if (expecting_operator == 0):
				if ((last_operator is not None) and (last_operator_name == "IN" or last_operator_name == "NOT IN")):
					this.assertNextTokenEquals(tokens, "(")
				
					(token,token_upper) = this.peekNextToken(tokens)
					if (token_upper == "SELECT"):
						this.assertNextTokenEquals(tokens, "SELECT")
						operand = this.parseSubSelectStatement(tokens, block)
						expr.addOperand(operand)
					else:
						values_list = this.parseScalarExpressionList(tokens, block)
						for value in values_list:
							if (value.isSelectStatementWithNonPortablePredicateHints()):
								this.addWarning(W_PORTABILITY, tokens, "SELECT statement with table hint passed to predicate "+last_operator_name+". The table hint equivalent will not be rendered for DB2. If possible, convert the SELECT statement into a SELECT INTO statement and move it out of the predicate statement.")
		
						operand_list = SQLServerObjects.OperandList(values_list, 1)
						expr.addOperand(operand_list)
					this.assertNextTokenEquals(tokens, ")")
				elif (token_upper == "("):
					# Sub-expression
					this.assertNextTokenEquals(tokens, "(")
					sub_expr = this.parseScalarExpression(tokens, block)
					expr.addExpressionTree(sub_expr)
					this.assertNextTokenEquals(tokens, ")")
				elif (token_upper == "CASE"):
					this.assertNextTokenEquals(tokens, "CASE")
					operand = this.parseCaseExpression(tokens, block)
					expr.addOperand(operand)
				elif (token_upper == "SELECT"):
					this.assertNextTokenEquals(tokens, "SELECT")
					operand = this.parseSubSelectStatement(tokens, block)
					expr.addOperand(operand)
				elif (token_upper == "CURRENT"):
					this.assertNextTokenEquals(tokens, "CURRENT")
					this.assertNextTokenEquals(tokens, "OF")
					(cursor_name, cursor_name_upper) = this.getNextTokenNotEOF(tokens)
					cursor = block.getDeclaredCursorByName(cursor_name)
					operand = SQLServerObjects.CurrentOfOperand(cursor)
					expr.addOperand(operand)
				else:
					if (token[0] == '@'):
						# It's a variable
						this.assertNextTokenIsVariable(tokens)
						(token, token_upper) = this.getNextTokenNotEOF(tokens)
						if (token[1] == '@'):
							# Special variable @@xyz
							(name,name_upper) = (token[2:],token_upper[2:])								
							if (not SQLServerObjects.SpecialVariableOperand.VALID_NAMES.has_key(name_upper)):
								this.die("Unknown special variable '"+name+"' at "+tokens.getPosition())
							if( name_upper == 'ROWCOUNT' ):
								proc = block.getProc()
								proc.setUsesROWCOUNT()
								last_stmt = block.getLastStatement()
								if (isinstance(last_stmt, SQLServerObjects.MultiRowStatement)):
									if (isinstance(last_stmt, SQLServerObjects.SelectIntoStatement)):
										this.die("@@ROWCOUNT may not be used to check SELECT INTO: procedure '"+block.getProcName()+"' at "+tokens.getPosition())
									if (isinstance(last_stmt, SQLServerObjects.SetStatement)):
										this.die("@@ROWCOUNT may not be used to check SET: procedure '"+block.getProcName()+"' at "+tokens.getPosition())
								else:
									this.die("@@ROWCOUNT may only be used to check INSERT, DELETE, UPDATE and SELECT (but not SELECT INTO): procedure '"+block.getProcName()+"' at "+tokens.getPosition())
							if( name_upper == 'IDENTITY' ):
								this.addWarning(W_BEST_PRACTISE, tokens, "Do you really require global identity? It is recommended that you replace this with scope level identity by using SCOPE_IDENTITY(). Global identities don't play well with triggers (like the ones that Config Migrator and the Realtime Audit Trail use). But if your technical lead believes you require global identity and agrees to this then use PDF_GET_IDENTITY().")
							operand = SQLServerObjects.SpecialVariableOperand(name)
							expr.addOperand(operand)
						else:
							# Normal variable
							name = this.stripStatementTerminator(token[1:])
							
							variable = block.getVariableByName(name)
							operand = SQLServerObjects.VariableOperand(variable)
							expr.addOperand(operand)
							
							if (isinstance(variable, SQLServerObjects.ParameterVariable)):
								# It's a parameter variable used as part of an rvalue. If it's 
								# marked for OUTPUT then it can be marked for INPUT too, otherwise
								# it should be marked as an exclusive OUTPUT parameter.
								if (not parsing_exec_statement):
									# If we're parsing an EXEC then we don't yet know if the variable
									# is being passed in as an OUTPUT parameter. If it is then it's
									# an lvalue not an rvalue, so we skip this and defer it until we
									# do know how it's being used
									variable.flagAsRValue()
									block.noteRValueUsage(variable.getName())
					else:
						(token2, token2_upper) = this.peekNextToken(tokens, 2)
						if (token2_upper == "("):
							# It looks like a function, confirm
							withoutprefix = this.stripFunctionNamePrefix(token_upper)
							if (this.getFunctionReturnType(withoutprefix) is None):
								this.die("Unknown function '"+token+"' at "+tokens.getPosition())
								
							#ensure that UDFs are called with the dbo prefix
							#if( withoutprefix != token_upper ):
							#	if ( string.upper(SQLServerObjects.FunctionOperand.VALID_NAMES[withoutprefix][2]) == "DBO."): 
							#			this.die("User Defined Function " + withoutprefix + " must be called with the 'dbo.' prefix")
	
							if (SQLServerObjects.FunctionOperand.VALID_NAMES.has_key(withoutprefix)):
								fn_operand = SQLServerObjects.FunctionOperand(withoutprefix)
								# Warn that using a global identity is not a best practise
								if (fn_operand.getName() == 'PDF_GET_IDENTITY'):
									this.addWarning(W_BEST_PRACTISE, tokens, "Do you really require global identity? It is recommended that you replace this with scope level identity by using SCOPE_IDENTITY(). Global identities don't play well with triggers (like the ones that Config Migrator and the Realtime Audit Trail use). But if your technical lead believes you require global identity and agrees to this then use PDF_GET_IDENTITY().")
							else:
								fn = this.known_funcs[withoutprefix]
								fn_operand = SQLServerObjects.UserDefinedFunctionOperand(fn)
								
							this.getNextTokenNotEOF(tokens)
							this.assertNextTokenEquals(tokens, "(")
							arg_list = this.parseScalarExpressionList(tokens, block, fn_operand, fn_operand.getMinArgCount())
							
							for param in arg_list:
								# DB2 doesn't like NULL literal values as function parameters
								# because it can't determine the type.
								if (param.isLiteralValue("NULL") and not this.functionAllowsLiteralNULLParameters(withoutprefix)):
									this.addWarning(W_PORTABILITY, tokens, "Illegal NULL literals passed to function "+withoutprefix+" (CAST them or use local variables)")
	
								# DB2 doesn't allow sub-selects as function parameters, except for EXISTS
								if (withoutprefix != "EXISTS"):
									if (param.isSelectStatement()):
										this.addWarning(W_PORTABILITY, tokens, "SELECT statement passed to function "+withoutprefix+" (use a local variable)")
								# DB2 doesn't allow tablehints in selects in EXISTS
								else:
									if (param.isSelectStatementWithNonPortablePredicateHints()):
										this.addWarning(W_PORTABILITY, tokens, "SELECT statement with table hint passed to predicate "+withoutprefix+". The table hint equivalent will not be rendered for DB2")
							# Check if it's the AVG function.
							if (withoutprefix.upper() == "AVG"):
								# The different platforms vary in their return type for the
								# AVG function. Some use the type of the input expression 
								# (SQL Server, DB2) while others (Oracle) always return an INT value.
								# To get around this we require that the input expression is first
								# explicitly CAST to an appropriate type. Oracle then seems to conform
								# to the behaviour of the other platforms.
								#
								# We allow AVG(DISTINCT CAST(expr))
								param = arg_list[0]
								if (param.isLiteralValue("DISTINCT")):
									if (not param.getRoot().getExpr().isFunctionCall("CAST")):
										this.addWarning(W_PORTABILITY, tokens, "Non-portable: AVG must take an explicit CAST expression")
								elif (not param.isFunctionCall("CAST")):
									this.addWarning(W_PORTABILITY, tokens, "Non-portable: AVG must take an explicit CAST expression")
						
							# check the PDF_DATEDIFF Function
							if (withoutprefix.upper() == "PDF_DATEDIFF"):
								# we do not support the following datepart values for PDF_DATEDIFF (quarter, dayofyear, weekday and week)
								param = arg_list[0]
								if ((param.isLiteralValue("'QUARTER'")) or (param.isLiteralValue("'DAYOFYEAR'")) or 
									(param.isLiteralValue("'WEEK'")) or (param.isLiteralValue("'WEEKDAY'")) ):
									this.die("Invalid datepart value '"+arg_list[0].toTSQLString()+"' for PDF_DATEDIFF at "+tokens.getPosition()+
									"\nSupported Values include - year, month, day, hour, minute, second and millisecond.")

							if (withoutprefix.upper() == "PDF_SUBSTRING"):
								# Ensure that the 2nd argument to PDF_SUBSTRING  is greater than 0.
								# MSSQL Server allows the 2nd argument to SUBSTRING to be less than equal to 0, 
								# but other platforms (DB2, Oracle) don't
								param = arg_list[1];
								if( param.toTSQLString() == '0' or param.toTSQLString()[0] == '-'): 
									this.addWarning(W_PORTABILITY, tokens, "Second argument of PDF_SUBSTRING is equal to or less than zero. This is only valid for MSSQL Server. Choose a value greater than zero and adjust the third argument appropriately.") 

							operand_list = SQLServerObjects.OperandList(arg_list)
							fn_operand.setArgList(operand_list)
							this.assertNextTokenEquals(tokens, ")")
							
							expr.addOperand(fn_operand)
						else:
							(token, token_upper) = this.getNextTokenNotEOF(tokens)

							# Check for a literal value quoted with double quotes.
							# This is either a double quoted string literal or a quoted identifier.
							# Neither are supported.
							(f,l) = (token.strip()[0], token.strip()[-1])
							if (f == '"' and l == '"'):
								this.addWarning(W_PORTABILITY, tokens, "Double quoted string literals are not supported on all platforms.")

							# Temporary table prefix and column name (e.g #tmp_table.column_name)
							if (token[0] == '#'):
								operand = SQLServerObjects.TempTableColumnOperand(token)	
							# DISTINCT clause in a function
							elif (token_upper == "DISTINCT"):
								sub_expr = this.parseScalarExpression(tokens, block)
								operand = SQLServerObjects.DistinctLiteralOperand(sub_expr)	
							# Literal/column name
							else:
								operand = SQLServerObjects.LiteralOperand(this.stripStatementTerminator(token))
							expr.addOperand(operand)
							
							if (operand.isEmptyString()):
								operand.setAllowEmptyString(this.suppress_portability_warnings)
							
			else:
				if (parsing_unary_operator_value):
					return expr
			
				#
				# Check for an operator, if we don't find one then we're done.
				# We need a little magic here to recombine IS NOT and IS NOT NULL
				# which have been broken up by the tokenizer
				#
				# Don't consume last part of the operator
				if (token_upper == "IS"):
					operator = token
					#
					# IS NULL or IS NOT NULL
					#
					(token, token_upper) = this.peekNextToken(tokens, 2)
					if (token_upper == "NOT"):
						this.assertNextTokenEquals(tokens, "IS")		# Consume the 'IS'
						operator = "IS NOT"
						
						# Make sure the operand is NULL
						(token, token_upper) = this.peekNextToken(tokens, 2)
						if (token_upper != "NULL"):
							this.die("Invalid operand '"+token+"'. Expected 'IS NOT NULL' at "+tokens.getPosition())
					elif (token_upper == "NULL"):
						operator = "IS"
					else:
						this.die("Invalid operand '"+token+"'. Expected 'IS NULL' at "+tokens.getPosition())
					(token, token_upper) = (operator, string.upper(operator))
				elif (token_upper == "NOT"):
					# we dont consider "NOT NULL" an operator
					(t, tu) = this.peekNextToken(tokens,2)
					if( tu == "NULL" ):
						break
							
					this.assertNextTokenEquals(tokens, "NOT")
					operator = token
					(token, token_upper) = this.peekNextToken(tokens)
					if (token_upper == "LIKE"):
						operator = "NOT LIKE"
					elif (token_upper == "IN"):
						operator = "NOT IN"
					else:
						this.die("Invalid operator. Expected 'NOT LIKE' or 'NOT IN' at "+tokens.getPosition())
					(token, token_upper) = (operator, string.upper(operator))
					
				if (not SQLServerObjects.Operator.VALID_OPERATORS.has_key(token_upper)): 
					this.swallowComments(tokens)
					break
				last_operator = SQLServerObjects.Operator(token)
				last_operator_name = token_upper
				expr.addOperator(last_operator)
				this.getNextTokenNotEOF(tokens)
			
			# Poor man's boolean toggle
			expecting_operator = (1 - expecting_operator)

		#return expr.simplify()
		return expr

	#---------------------------------------------------------------------------
	# Parse a boolean scalar expression.
	def parseBooleanScalarExpression(this, tokens, block):
		cond_expr = this.parseScalarExpression(tokens, block)
	
		if (not cond_expr.isBooleanType()):
			this.die("Boolean expression expected at "+tokens.getPosition()+"\nExpression: "+cond_expr.toTSQLString())
		if (cond_expr.isCoercibleBooleanType()):
			this.addWarning(W_GENERIC, tokens, "Is your boolean expression correct? {"+cond_expr.toTSQLString()+"}")
		if (cond_expr.isEqualsNullTest()):
			this.addWarning(W_GENERIC, tokens, "Comparisons with the NULL literal should use IS or IS NOT {"+cond_expr.toTSQLString()+"}")
		if (cond_expr.isIdenticalVariableComparison()):
			this.addWarning(W_GENERIC, tokens, "LHS and RHS are the same variable {"+cond_expr.toTSQLString()+"}")
		if (cond_expr.isIdenticalLiteralComparison()):
			this.addWarning(W_GENERIC, tokens, "LHS and RHS are the same literal/column name {"+cond_expr.toTSQLString()+"}")
		
		return cond_expr

	#---------------------------------------------------------------------------
	# Parse a comma separated list of scalar expressions. Typically this is
	# a list of arguments to a function.
	#
	# Note: CONVERT and CAST have some parameters that are
	# types (like VARCHAR(10)) and we need to retain this semantic info 
	#
	def parseScalarExpressionList(this, tokens, block, fn_operand=None, min_ls=None):
		fn_name = None
		min_list_size = 1
		if (fn_operand is not None):
			min_list_size = fn_operand.getMinArgCount()
			fn_name = fn_operand.getName()
		elif (min_ls is not None):
			min_list_size = min_ls

		expr_list = []
		min_list_count = min_list_size
		while(1):
			this.swallowComments(tokens)
			
			if (min_list_count > 0):
				#
				# There are still mandatory parameters left
				#
				parse_as_data_type = 0
				if ((len(expr_list) == 0) and (fn_name == "CONVERT")):
					parse_as_data_type = 1
				if ((len(expr_list) == 1) and (fn_name == "CAST")):
					parse_as_data_type = 1
				if (parse_as_data_type == 1):
					(type, size) = this.parseSQLType(tokens, OBJECT_TYPE_SCALAR_EXPR)
					
					if ((type == "VARCHAR") and (size[0] > 4000)):
						this.addWarning(W_PORTABILITY, tokens, "VARCHAR parameter size must be reduced to 4000, please review this.")
					if(( type == "BINARY") and (size[0] > 254 )):
						this.addWarning(W_PORTABILITY, tokens, "BINARY parameter size must be reduced to 254, please review this.")
					if(( type == "CHAR") and (size[0] > 254 )):
						this.addWarning(W_PORTABILITY, tokens, "CHAR parameter size must reduced to 254, please review this.")
					
					operand = SQLServerObjects.DataTypeOperand(type, size)
					expr = SQLServerObjects.ExpressionTree(block)
					expr.addOperand(operand)
					expr_list.append(expr)
				else:
					expr = this.parseScalarExpression(tokens, block)		
					expr_list.append(expr)
				min_list_count = min_list_count - 1
			else:
				# Check if there are any more parameters
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper != ")"):
					expr = this.parseScalarExpression(tokens, block)
					expr_list.append(expr)
					
			if ((len(expr_list) == 1) and (fn_name == "CAST")):
				separator_token = "AS"
			else:
				separator_token = ","
					
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == separator_token):
				this.getNextTokenNotEOF(tokens)
			else:
				if (len(expr_list) < min_list_size):
					this.die("Insufficient args (expected "+str(min_list_size)+") for scalar function '"+fn_operand.getName()+"' at "+tokens.getPosition())
				else:
					this.swallowComments(tokens)
					break
		return expr_list

	#---------------------------------------------------------------------------
	# Parse a comma separated list of scalar expressions with possible aliasing.
	# This is just a fancy way of saying the list entries may or may not be formatted
	# as 'alias = expr' or 'expr AS alias'. Used for the SELECT clause.
	#
	# Returns a list of pairs [expr, alias] where alias may be None
	#
	def parseAliasedScalarExpressionList(this, tokens, block):
		expr_list = []
		expr = None
		alias = None
		while(1):
			alias = None
			
			this.swallowComments(tokens)
			
			#
			# Look ahead to check for a possible (alias = expr) statement
			#
			(token, token_upper) = this.peekNextToken(tokens, 2)
			if (token_upper == "="):
				(alias, alias_upper) = this.getNextTokenNotEOF(tokens)
				this.assertNextTokenEquals(tokens, "=")
				expr = this.parseScalarExpression(tokens, block)
			else:
				this.swallowComments(tokens)
				
				# Nope, evaluate the first full expression
				expr = this.parseScalarExpression(tokens, block)
				
				# Then check for an (AS alias) clause
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper == "AS"):
					this.assertNextTokenEquals(tokens, "AS")
					(alias, alias_upper) = this.getNextTokenNotEOF(tokens)
				
				this.swallowComments(tokens)
					
			if (alias is not None):
				# Check for an alias with quotes. We don't allow these.
				(f,l) = (alias.strip()[0], alias.strip()[-1])
				if ((f == "'" and l == "'") or (f == '"' and l == '"')):
					this.addWarning(W_PORTABILITY, tokens, "Quoted column aliases ("+alias+") are not supported")
				elif (f == "'" or f == '"'):
					this.die("Quoted column aliases with names containing spaces are not supported")
				this.checkIdentifier(tokens, alias, TSQLParserTools.ID_TYPE_COLUMN_ALIAS)

			expr_list.append([expr, alias])
			
			this.swallowComments(tokens)
	
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.getNextTokenNotEOF(tokens)
			else:
				break

		return expr_list

	#---------------------------------------------------------------------------
	# Parse a 'simple' CASE function:
	#
	#	CASE input_expr WHEN when_expr THEN then_expr ... END
	# 'CASE' has been consumed
	def parseSimpleCaseExpression(this, tokens, block):
		input_expr = this.parseScalarExpression(tokens, block)
		case_expr = SQLServerObjects.SimpleCaseOperand(input_expr)
		
		while(1):
			this.assertNextTokenEquals(tokens, "WHEN")
			when_expr = this.parseScalarExpression(tokens, block)
			this.assertNextTokenEquals(tokens, "THEN")
			then_expr = this.parseScalarExpression(tokens, block)
		
			case_expr.addWhenClause(when_expr, then_expr)
			
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "ELSE"):
				this.assertNextTokenEquals(tokens, "ELSE")
				else_expr = this.parseScalarExpression(tokens, block)
				case_expr.addElseClause(else_expr)

			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "END"):
				this.assertNextTokenEquals(tokens, "END")
				break

		return case_expr

	#---------------------------------------------------------------------------
	# Parse a 'searched' CASE function:
	#
	#	CASE WHEN when_cond THEN then_expr ... END
	# 'CASE' has been consumed
	def parseSearchedCaseExpression(this, tokens, block):
		case_expr = SQLServerObjects.SearchedCaseOperand()
		
		while(1):
			this.assertNextTokenEquals(tokens, "WHEN")
			when_cond = this.parseScalarExpression(tokens, block)
			if (not when_cond.isBooleanType()):
				this.die("Boolean expression expected for WHEN at "+tokens.getPosition())

			this.assertNextTokenEquals(tokens, "THEN")
			then_expr = this.parseScalarExpression(tokens, block)
			
			case_expr.addWhenClause(when_cond, then_expr)
			
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "ELSE"):
				this.assertNextTokenEquals(tokens, "ELSE")
				else_expr = this.parseScalarExpression(tokens, block)
				case_expr.addElseClause(else_expr)

			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "END"):
				this.assertNextTokenEquals(tokens, "END")
				break

		return case_expr

	#---------------------------------------------------------------------------
	# Parse a CASE function. Determines if this is a simple or searched
	# CASE expression and defers to the appropriate routine.
	# 'CASE' has been consumed
	def parseCaseExpression(this, tokens, block):
		this.swallowComments(tokens)
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "WHEN"):
			return this.parseSearchedCaseExpression(tokens, block)
		else:
			return this.parseSimpleCaseExpression(tokens, block)

	#---------------------------------------------------------------------------
	# Parse one or more column names in formatted as col1, ..., coln
	def parseColumnList(this, tokens):
		cols = []
		while(1):
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			cols.append(token)
			this.swallowComments(tokens)
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.assertNextTokenEquals(tokens, ",")
				this.swallowComments(tokens)
			else:
				break
		return cols
		
	#---------------------------------------------------------------------------
	# Parse one or more column names in formatted as col1, ..., coln.
	# This method also handles CASE statements.
	def parseGroupByColumnList(this, tokens, block):
		exprs = []
		while(1):
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "CASE"):
				this.assertNextTokenEquals(tokens, "CASE")
				operand = this.parseCaseExpression(tokens, block)
				expr = SQLServerObjects.ExpressionTree(block)
				expr.addOperand(operand)
			else:
				(token, token_upper) = this.getNextTokenNotEOF(tokens)
				expr = SQLServerObjects.ExpressionTree(block)
				operand = SQLServerObjects.LiteralOperand(token)
				expr.addOperand(operand)
			exprs.append(expr)
			this.swallowComments(tokens)
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.assertNextTokenEquals(tokens, ",")
				this.swallowComments(tokens)
			else:
				break
		return exprs

	#---------------------------------------------------------------------------
	# Parse one or more variable names in formatted as @var1, ..., @varn
	def parseVariableList(this, tokens):
		vars = []
		while(1):
			this.assertNextTokenIsVariable(tokens)
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			vars.append(token)
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.assertNextTokenEquals(tokens, ",")
			else:
				break
		return vars
		
	#---------------------------------------------------------------------------
	# Parse a {(variable|column) = expr} assignment statement
	# Returns a tuple: [lval, expr]
	def parseAssignment(this, tokens, block, lval_is_variable):
		if (lval_is_variable == 1):
			this.assertNextTokenIsVariable(tokens)
		(lvalue, lvalue_upper) = this.getNextTokenNotEOF(tokens)
		this.assertNextTokenEquals(tokens, "=")
		expr = this.parseScalarExpression(tokens, block)
		
		if (lval_is_variable == 1):
			# Flag it as being written to. We do this
			# after evaluating the expression so that
			# @var = @var + 1
			# is evaluated as a read then a write.
			var = block.getVariableByName(lvalue[1:])
			block.flagVariableAsLValue(var)
			block.noteLValueUsage(var.getName())

			# Check for implicit type conversions
			var_type = var.getType()
			expr_type = expr.getType()
			if (SQLServerObjects.IsNonPortableImplicitConversion(var_type, expr_type)):
				this.addWarning(W_PORTABILITY, tokens, "Possible non-portable implicit conversion ("+expr_type+" to "+var_type+"); variable: '"+var.toTSQLVariable()+"'; proc: '"+block.getProcName()+"'")

			# Check if we have a case where "@var = @var" which probably means
			# a typo in an SELECT INTO statement and we're assigning a variable to itself
			# rather than assigning
			if (lvalue.upper() == expr.toTSQLString().upper()):
				this.addWarning(W_GENERIC, tokens, "Assigning the variable "+lvalue+" to itself")
		else:
			# Check if we have a case where "literal = literal" which probably means
			# a typo in an UPDATE statement's SET clause and we're assigning a column to itself
			# rather than assigning a variable value to that column
			if (lvalue.upper() == expr.toTSQLString().upper()):
				this.addWarning(W_GENERIC, tokens, "Assigning the literal (column value?) "+lvalue+" to itself")

		return [lvalue, expr]

	#---------------------------------------------------------------------------
	# Parse a comma separated list of (variable|column) = expr statements
	# Returns a list of tuples: [variable name, expr]
	def parseAssignmentList(this, tokens, block, lvals_are_variables):
		stmts = []
		while(1):
			this.swallowComments(tokens)
			pair = this.parseAssignment(tokens, block, lvals_are_variables)
			stmts.append(pair)
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.assertNextTokenEquals(tokens, ",")
			else:
				break
		return stmts

	#---------------------------------------------------------------------------
	# Parse one or more column names in formatted as (col1, ..., coln)
	# "(" has not been read.  Will read final ")".
	def parseConstraintColumns(this, tokens):
		(token, token_upper) = this.peekNextToken(tokens)
		this.assertNextTokenEquals(tokens, "(")
		constraint_cols = this.parseColumnList(tokens)
		this.assertNextTokenEquals(tokens, ")")
		
		return constraint_cols

	#---------------------------------------------------------------------------
	# Parse a standard alter table definition
	# "ALTER TABLE" has already been read.  Will read final ")".
	def parseAlterTable(this, tokens):
		(table_name, table_name_upper) = this.getNextTokenNotEOF(tokens)

		if (not this.known_tables.has_key(table_name_upper)):
			this.die("ALTER TABLE statement for unknown table '"+table_name+"' at "+tokens.getPosition())
		table = this.known_tables[table_name_upper]
		
		(token, token_upper) = this.peekNextToken(tokens)
		
		if (token_upper == "ADD"):
			this.getNextTokenNotEOF(tokens)
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "CONSTRAINT"):
				this.getNextTokenNotEOF(tokens)
				(constraint_name, constraint_name_upper) = this.getNextTokenNotEOF(tokens)
				# Check what type of constraint we're adding
				(token, token_upper) = this.peekNextToken(tokens)

				if (token_upper == "PRIMARY"):
					#
					# ALTER TABLE abc ADD CONSTRAINT xyz PRIMARY KEY
					#
					this.getNextTokenNotEOF(tokens)
					this.assertNextTokenEquals(tokens, "KEY")
					(pkclustered, pkclustered_upper) = this.peekNextToken(tokens)
					clustered = -1
					if (pkclustered_upper == "NONCLUSTERED"):
						clustered = 0
						this.getNextTokenNotEOF(tokens)
					elif (pkclustered_upper == "CLUSTERED"):
						clustered = 1
						this.getNextTokenNotEOF(tokens)
					else:
						clustered = 1

					constraint_cols = this.parseConstraintColumns(tokens)
					this.checkIdentifier(tokens, constraint_name, TSQLParserTools.ID_TYPE_CONSTRAINT)
					this.checkColumnsNonNullable(tokens, table, constraint_cols, "PRIMARY KEY")
					
					table.setPrimaryKeyConstraint(constraint_name, constraint_cols, clustered)
					return

				if (token_upper == "FOREIGN"):
					#
					# ALTER TABLE abc ADD CONSTRAINT xyz FOREIGN KEY
					#
					this.getNextTokenNotEOF(tokens)
					this.assertNextTokenEquals(tokens, "KEY")
					local_cols = this.parseConstraintColumns(tokens)
					this.assertNextTokenEquals(tokens, "REFERENCES")
					(ref_table, ref_table_upper) = this.getNextTokenNotEOF(tokens)
					ref_cols = this.parseConstraintColumns(tokens)
					# Check for ON DELETE CASCADE.  This is the lowest common denominator common between 
					# the platforms, we dont support any other ON DELETE or any ON UPDATE clauses.
					on_delete_cascade = this.parseOnDeleteCascade(tokens)
					
					this.checkIdentifier(tokens, constraint_name, TSQLParserTools.ID_TYPE_CONSTRAINT)
					table.addForeignKeyConstraint(constraint_name, local_cols, ref_table, ref_cols, on_delete_cascade)
					return

				if (token_upper == "DEFAULT"):
					#
					# ALTER TABLE abc ADD CONSTRAINT xyz DEFAULT (val)
					#
					this.assertNextTokenEquals(tokens, "DEFAULT")
					def_expr = this.parseScalarExpression(tokens, None)
					this.assertNextTokenEquals(tokens, "FOR")
					(column_name, column_name_upper) = this.getNextTokenNotEOF(tokens)
					this.checkIdentifier(tokens, constraint_name, TSQLParserTools.ID_TYPE_CONSTRAINT)
					table.addDefaultConstraint(constraint_name, column_name, def_expr)
					return

				if (token_upper == "CHECK"):
					#
					# ALTER TABLE abc ADD CONSTRAINT xyz CHECK (cond)
					#
					this.assertNextTokenEquals(tokens, "CHECK")
					condition = this.parseBooleanScalarExpression(tokens, None)
					this.checkIdentifier(tokens, constraint_name, TSQLParserTools.ID_TYPE_CONSTRAINT)
					table.addCheckConstraint(constraint_name, condition)
					return

				if (token_upper == "UNIQUE"):
					#
					# ALTER TABLE abc ADD CONSTRAINT xyz UNIQUE
					#
					this.getNextTokenNotEOF(tokens)

					(uqclustered, uqclustered_upper) = this.peekNextToken(tokens)
					clustered = -1
					if (uqclustered_upper == "NONCLUSTERED"):
						this.assertNextTokenEquals(tokens, "NONCLUSTERED")
						clustered = 0
					elif (uqclustered_upper == "CLUSTERED"):
						this.assertNextTokenEquals(tokens, "CLUSTERED")
						clustered = 1
					else:
						# Default to CLUSTERED
						clustered = 0

					constraint_cols = this.parseConstraintColumns(tokens)
					this.checkIdentifier(tokens, constraint_name, TSQLParserTools.ID_TYPE_CONSTRAINT)
					this.checkColumnsNonNullable(tokens, table, constraint_cols, "UNIQUENESS")
					table.addUniquenessConstraint(constraint_name, clustered, constraint_cols)
					return

		this.die("Unrecognized ALTER TABLE statement at "+tokens.getPosition())
		
	#---------------------------------------------------------------------------
	# Parse an ON DELETE CASCADE clause in the foreign key declaration
	def parseOnDeleteCascade(this, tokens):
		(token, token_upper) = this.peekNextToken(tokens)
		if token_upper == "ON":
			this.getNextTokenNotEOF(tokens)
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			if token_upper == "DELETE":
				(token, token_upper) = this.peekNextToken(tokens)
				if token_upper == "CASCADE":
					# consume the token
					this.assertNextTokenEquals(tokens, "CASCADE")
					return True
				else:
					this.die("Invalid ON DELETE clause for foreign key: ["+token_upper+"].  "+\
						"We only support ON DELETE CASCADE.  At "+tokens.getPosition())
			else:
				this.die("Invalid rules clause for foreign key: [ON "+token_upper+"].  "+\
					"We only support ON DELETE CASCADE.  At "+tokens.getPosition())		
		else:
			return False

	#---------------------------------------------------------------------------
	# Parse a standard create index definition
	# "CREATE" has already been read.  Will read final ")".
	def parseCreateIndex(this, tokens):
		unique = 0
		clustered = 0

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "UNIQUE"):
			this.getNextTokenNotEOF(tokens)
			unique = 1
			
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "CLUSTERED"):
			this.getNextTokenNotEOF(tokens)
			clustered = 1
		elif (token_upper == "NONCLUSTERED"):
			this.getNextTokenNotEOF(tokens)
			clustered = 0

		this.assertNextTokenEquals(tokens, "INDEX")
		(index_name, index_name_upper) = this.getNextTokenNotEOF(tokens)

		this.assertNextTokenEquals(tokens, "ON")
		(table_name, table_name_upper) = this.getNextTokenNotEOF(tokens)

		if (not this.known_tables.has_key(table_name_upper)):
			this.die("CREATE INDEX statement for unknown table '"+table_name+"' at "+tokens.getPosition())
		table = this.known_tables[table_name_upper]
		
		index_cols = this.parseConstraintColumns(tokens)
		this.checkIdentifier(tokens, index_name, TSQLParserTools.ID_TYPE_CONSTRAINT)

		table.addIndex(index_name, unique, clustered, index_cols)

	#---------------------------------------------------------------------------
	# Parse one or more rights formatted as right1, ..., right n
	# "GRANT" has already been read.  Will read "ON".
	def parseGrantRights(this, tokens):
		(token, token_upper) = this.peekNextToken(tokens)
		rights = []
		while(token_upper != "ON"):
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			
			if (token_upper not in TSQL_RIGHTS):
				this.die("Unknown right '"+token+"' granted at "+tokens.getPosition())

			rights.append(token)
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.getNextTokenNotEOF(tokens)
		this.assertNextTokenEquals(tokens, "ON")
		
		return rights

	#---------------------------------------------------------------------------
	# Parse a grant statement in conjunction with static object creation (i.e.
	# following the CREATE statement.
	def parseGrant(this, tokens):
		rights = this.parseGrantRights(tokens)
		
		(object_name, object_name_upper) = this.getNextTokenNotEOF(tokens)

		this.assertNextTokenEquals(tokens, "TO")
		(grantee, grantee_upper) = this.getNextTokenNotEOF(tokens)
		this.checkIdentifier(tokens, grantee, TSQLParserTools.ID_TYPE_USERNAME)

		object = None
		if (this.known_tables.has_key(object_name_upper)):
			object = this.known_tables[object_name_upper]
		elif (this.known_procs.has_key(object_name_upper)):
			object = this.known_procs[object_name_upper]
		elif (this.known_funcs.has_key(object_name_upper)):
			object = this.known_funcs[object_name_upper]
		elif (this.known_views.has_key(object_name_upper)):
			object = this.known_views[object_name_upper]
		else:
			this.die("GRANT statement for unknown object '"+object_name+"' at "+tokens.getPosition())

		for right in rights:
			object.addPrivilege(right, grantee)

	#---------------------------------------------------------------------------
	def parsePrint(this, tokens):
		(token, token_upper) = this.peekNextToken(tokens)

		# If there was a string specified after the print
		if (token[0] in ("'", '"')):
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			return token
		else:
			return ""

	#---------------------------------------------------------------------------
	# Parse a comma separated list of procedure parameter declarations with optional
	# default values.
	def parseProcParameters(this, tokens, proc):
		varlist = []

		while(1):
			this.swallowComments(tokens)
			
			this.assertNextTokenIsVariable(tokens)
			(var_name, var_name_upper) = this.getNextTokenNotEOF(tokens)
			(var_type, var_size) = this.parseSQLType(tokens, OBJECT_TYPE_PROC_PARAM)
			
			this.checkIdentifier(tokens, var_name[1:], TSQLParserTools.ID_TYPE_PROC_PARAM)
			variable = SQLServerObjects.ParameterVariable(var_name[1:], var_type, var_size)
			variable.setInputParam()		# All TSQL parameters are implicitly INPUT parameters
			
			(token, token_upper) = this.peekNextToken(tokens)
			def_val = None
			if (token_upper == "="):
				# Default value
				this.addWarning(W_PORTABILITY, tokens, "DEFAULT value for parameter '"+var_name+"' is not portable (in '"+proc.getProcName()+"')")
				this.assertNextTokenEquals(tokens, "=")
				def_val = this.parseScalarExpression(tokens, proc)
				variable.setDefaultValue(def_val)
				
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "OUTPUT"):
				this.assertNextTokenEquals(tokens, "OUTPUT")
				variable.setOutputParam()
			elif (token_upper == "OUT"):
				this.assertNextTokenEquals(tokens, "OUT")
				variable.setOutputParam()
				
			if ((variable.isInputOutputParam()) or (variable.isOutputParam())):
				if (def_val is not None):
					# OUT or IN/OUT parameter with a default value. Oracle doesn't allow this
					# and to be honest it's DUMB. This kind of parameter implies that the caller
					# must use a variable when calling this routine, which means at some point they
					# need to initialize that var. A simple test will confirm for the reader that
					# SQL Server ignores the default expression for OUTPUT parameters.
					this.addWarning(W_PORTABILITY, tokens, "OUTPUT parameter '"+var_name+"' with default expression in proc '"+proc.getProcName()+"'")
				
				alt_tsql_type = variable.getDataType().getVariableSizedAlternative()
				if (alt_tsql_type is not None):
					tsql_name = variable.toTSQLVariable()
					tsql_type = variable.getDataType().getTSQLType()
					# Oracle doesn't include size specifiers for procedure parameters.
					# This means that unsized types (like CHAR) should not be used
					# as output parameters, since the caller will not be able to determine the
					# size in the returned value. So chances are you'll get back a CHAR(4000)
					# right padded with spaces instead of the CHAR(2) literal you expected.
					this.addWarning(W_PORTABILITY, tokens, "Use "+alt_tsql_type+" instead of fixed width "+tsql_type+" type for OUTPUT parameter "+tsql_name+" in proc '"+proc.getProcName()+"'")
					
				tsql_type = variable.getDataType().getTSQLType()
				if (tsql_type == "TEXT"):
					tsql_name = variable.toTSQLVariable()
					# SQL Server doesn't support TEXT output parameters so don't try to
					# deal with them at all
					this.addWarning(W_GENERIC, tokens, "TEXT parameters may not be used as OUTPUT parameters ("+tsql_name+") in proc '"+proc.getProcName()+"'")
			
			varlist.append(variable)

			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.getNextTokenNotEOF(tokens)
			else:
				this.swallowComments(tokens)
				break

		return varlist

	#---------------------------------------------------------------------------
	# Parse a comma separated list of func parameter declarations with optional
	# default values.
	# The opening brace (mandatory) has been consumed
	def parseFuncParameters(this, tokens, func):
		varlist = []
		
		#
		# Functions may have an empty () parameter list (in fact they _must_
		# have braces, regardless), so we check for a brace and return immediately
		# if we find one
		#
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == ")"):
			return varlist

		while(1):
			this.swallowComments(tokens)
		
			this.assertNextTokenIsVariable(tokens)
			(var_name, var_name_upper) = this.getNextTokenNotEOF(tokens)
			(token, token_upper) = this.peekNextToken(tokens)
			if( token_upper == "AS"):	#ignore optional AS
				this.assertNextTokenEquals(tokens, "AS")
			(var_type, var_size) = this.parseSQLType(tokens, OBJECT_TYPE_FUNC_PARAM)
			
			this.checkIdentifier(tokens, var_name[1:], TSQLParserTools.ID_TYPE_PROC_PARAM)
			variable = SQLServerObjects.ParameterVariable(var_name[1:], var_type, var_size)
			variable.setInputParam()		# All TSQL parameters are implicitly INPUT parameters

			(token, token_upper) = this.peekNextToken(tokens)
			def_val = None
			if (token_upper == "="):
				# Default value
				this.assertNextTokenEquals(tokens, "=")
				def_val = this.parseScalarExpression(tokens, func)
				variable.setDefaultValue(def_val)
				
			varlist.append(variable)

			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.getNextTokenNotEOF(tokens)
			else:
				this.swallowComments(tokens)
				break
		
		return varlist

	#---------------------------------------------------------------------------
	# Parse a variable declaration
	# "DECLARE" has been consumed and we know we're declaring a variable (not
	# a cursor)
	#
	# Returns a list of Variable instances
	def parseVariableDeclaration(this, tokens):
		variables = []
		while(1):
			this.assertNextTokenIsVariable(tokens)
			(var_name, var_name_upper) = this.getNextTokenNotEOF(tokens)
			(var_type, var_size) = this.parseSQLType(tokens, OBJECT_TYPE_VARIABLE)
			this.checkIdentifier(tokens, var_name[1:], TSQLParserTools.ID_TYPE_LOCAL_VAR)
			variable = SQLServerObjects.Variable(var_name[1:], var_type, var_size)
			variables.append(variable)

			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.getNextTokenNotEOF(tokens)
			else:
				break
		
		return variables
		
	#---------------------------------------------------------------------------
	# Parse a "qualify" expression:
	#
	#	QUALIFY(schema, object)
	#
	# QUALIFY has been consumed
	# Returns a QualifiedObject instance
	def parseQualifiedNameFunction(this, tokens):
		this.assertNextTokenEquals(tokens, "(")
		(schema, schema_upper) = this.getNextTokenNotEOF(tokens)
		this.assertNextTokenEquals(tokens, ",")
		(object_name, object_name_upper) = this.getNextTokenNotEOF(tokens)
		this.assertNextTokenEquals(tokens, ")")
		
		if (object_name.startswith("#")):
			this.die("Qualified temporary tables are not supported at "+tokens.getPosition())
		
		return SQLServerObjects.QualifiedObject(schema, object_name)

	#---------------------------------------------------------------------------
	# Parse a table hint expression.
	# "WITH" has been consumed, "(" has NOT
	#
	def parseTableHintExpression(this, tokens, table_expr):
		this.assertNextTokenEquals(tokens, "(")

		while(1):
			(hint_type, hint_type_upper) = this.getNextTokenNotEOF(tokens)
			if (hint_type_upper == "INDEX"):
				(token, token_upper) = this.peekNextToken(tokens)
				if( token_upper == "=" ):
					this.die("Table Hint 'WITH INDEX = index1' is deprecated, replace with 'WITH INDEX(index1)")
				this.assertNextTokenEquals(tokens, "(")
				while(1):
					(index_name, index_name_upper) = this.getNextTokenNotEOF(tokens)
					table_expr.addIndexHint(index_name)
					(token, token_upper) = this.peekNextToken(tokens)
					if (token_upper == ","):
						this.assertNextTokenEquals(tokens, ",")
					else:
						break

				this.assertNextTokenEquals(tokens, ")")
			else:
				if (table_expr.isValidHintType(hint_type)):
					table_expr.addHint(hint_type)
				else:
					this.die("Unknown table hint '"+hint_type+"' at "+tokens.getPosition())

			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.assertNextTokenEquals(tokens, ",")
			else:
				if (token_upper == ")"):
					break
		
		this.assertNextTokenEquals(tokens, ")")

	#---------------------------------------------------------------------------
	# Parse a table name expression:
	#
	#	<name> [AS <synonym>] [(hints)]
	#
	# Returns a SimpleTableExpression instance
	# was found
	def parseTableNameExpression(this, tokens, block):
		table_synonym = None
		
		(table_name, table_name_upper) = this.getNextTokenNotEOF(tokens)
		table_name = this.stripStatementTerminator(table_name)
		table_name_upper = this.stripStatementTerminator(table_name_upper)

		if( table_name_upper == "SYSOBJECTS" ):
			this.die(" Constructs with tablename 'sysobjects' are not supported. " +  
				"\n If you are using IF EXISTS(...), use the appropriate PDF_*_EXISTS function" + 
				"\n e.g PDF_TABLE_EXISTS, PDF_VIEW_EXISTS, PDF_FUNC_EXISTS, PDF_PROC_EXISTS,etc" )

		if (table_name_upper == QUALIFY_FUNCTION):
			table_name = this.parseQualifiedNameFunction(tokens)
		else:
			table_name = SQLServerObjects.QualifiedObject(None, table_name)

		table_synonym = None
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "AS"):
			this.assertNextTokenEquals(tokens, "AS")
			(table_synonym, table_synonym_upper) = this.getNextTokenNotEOF(tokens)
		else:
			if ((token_upper not in TSQL_STATEMENTS) and (not tokens.isComment(token_upper))):
				if (token_upper not in ("WITH", "(", ")", "INNER", "OUTER", "LEFT", "RIGHT", "FULL", "JOIN", "CROSS", ",", "WHERE", "GROUP", "HAVING", "UNION", "ORDER", "COMPUTE", "FOR", "OPTION", "SET", "VALUES", "ON")):
					# This looks like a table alias
					(table_synonym, table_synonym_upper) = tokens.getNextToken()

		if (table_synonym is not None):
			# Check for an alias with quotes. We don't allow these.
			(f,l) = (table_synonym_upper.strip()[0], table_synonym_upper.strip()[-1])
			if ((f == "'" and l == "'") or (f == '"' and l == '"')):
				this.addWarning(W_PORTABILITY, tokens, "Quoted table aliases are not supported")
			elif (f == "'" or f == '"'):
				this.die("Quoted table aliases with names containing spaces are not supported at "+tokens.getPosition())

		table_expr = SQLServerObjects.SimpleTableExpression(table_name, table_synonym)

		#
		# Check for table hints
		#
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "WITH"):
			this.assertNextTokenEquals(tokens, "WITH")
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "("):
				this.parseTableHintExpression(tokens, table_expr)
			else:
				this.die("Bracketed table hint expression must follow WITH at "+tokens.getPosition())
		else:
			# Check if WITH has perhaps been omitted
			(token2, token2_upper) = this.peekNextToken(tokens, 2)
			if ((token2 is not None) and table_expr.isValidHintType(token2_upper)):
				this.parseTableHintExpression(tokens, table_expr)
	
		if (table_expr.usesTempTable()):
			proc = block.getProc()
			if (this.known_temp_tables.has_key(table_name_upper)):
				proc.addOutOfScopeTempTable(this.known_temp_tables[table_name_upper])
	
		return table_expr

	#---------------------------------------------------------------------------
	# Parse a JOIN exression. This may consume no tokens (in the case that no
	# join is specified). Parses ',' as an implicit CROSS JOIN
	#
	# Returns None if no join is specified, or a string representation of
	# the join, all uppercase, single spaces.
	def parseJoinType(this, tokens):
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "INNER"):
			this.assertNextTokenEquals(tokens, "INNER")
			this.assertNextTokenEquals(tokens, "JOIN")
			return "INNER JOIN"
		elif (token_upper == "LEFT"):
			this.assertNextTokenEquals(tokens, "LEFT")
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "OUTER"):
				this.assertNextTokenEquals(tokens, "OUTER")
				this.assertNextTokenEquals(tokens, "JOIN")
				return "LEFT OUTER JOIN"
			this.assertNextTokenEquals(tokens, "JOIN")
			return "LEFT JOIN"
		elif (token_upper == "RIGHT"):
			this.assertNextTokenEquals(tokens, "RIGHT")
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "OUTER"):
				this.assertNextTokenEquals(tokens, "OUTER")
				this.assertNextTokenEquals(tokens, "JOIN")
				return "RIGHT OUTER JOIN"
			this.assertNextTokenEquals(tokens, "JOIN")
			return "RIGHT JOIN"
		elif (token_upper == "FULL"):
			this.assertNextTokenEquals(tokens, "FULL")
			if (token_upper == "OUTER"):
				this.assertNextTokenEquals(tokens, "OUTER")
				this.assertNextTokenEquals(tokens, "JOIN")
				return "FULL OUTER JOIN"
			this.assertNextTokenEquals(tokens, "JOIN")
			return "FULL JOIN"
		elif (token_upper == "JOIN"):
			this.assertNextTokenEquals(tokens, "JOIN")
			return "JOIN"
		elif (token_upper == "CROSS"):
			this.assertNextTokenEquals(tokens, "CROSS")
			this.assertNextTokenEquals(tokens, "JOIN")
			return "CROSS JOIN"
		elif (token_upper == ","):
			this.assertNextTokenEquals(tokens, ",")
			return "CROSS JOIN"

		return None		# No join found			

	#---------------------------------------------------------------------------
	# Parse a join expression. This is everything from the join type statement
	# on (e.g. LEFT JOIN T1 ON ...) and recursively handles multiple joins.
	#
	# We return an instance of SQLServerObjects.JoinedTableExpression
	# with the left table expression unspecified. The caller is
	# responsible for setting this
	#
	def parseJoinExpression(this, tokens, block, left_table_expr):
		#
		# Check for a join type, if we don't find one then we are done here
		#
		join_type = this.parseJoinType(tokens)
		if (join_type is None):
			return None
	
		#
		# We have a join expression which requires a right hand table expression, 
		# so check for it. We only look for a table name. We handle complex table
		# expressions (i.e. additional joins) recursively below.
		#
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "("):
			this.assertNextTokenEquals(tokens, "(")
			right_table_expr = this.parseTableExpression(tokens, block)
			this.assertNextTokenEquals(tokens, ")")
		else:
			right_table_expr = this.parseTableNameExpression(tokens, block)
		
		#
		# Parse the join conditional expression, if present
		#
		join_condition = None
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "ON"):
			this.assertNextTokenEquals(tokens, "ON")
			join_condition = this.parseBooleanScalarExpression(tokens, block)
		elif (join_type != "CROSS JOIN"):
			this.die("Joins other than CROSS JOINS must have a join condition at "+tokens.getPosition())
			
		joined_table_expr = SQLServerObjects.JoinedTableExpression(left_table_expr, join_type, right_table_expr, join_condition)
			
		#
		# Attempt to recurse at this point
		#
		additional_join_expr = this.parseJoinExpression(tokens, block, joined_table_expr)
		if (additional_join_expr is not None):
			return additional_join_expr

		return joined_table_expr
		
	#---------------------------------------------------------------------------
	# Parse a table expression. This is a logical expression representing a table
	# and may consist of a join of two tables
	#
	def parseTableExpression(this, tokens, block):
		this.swallowComments(tokens)
	
		#
		# Check if the table expression is a derived table (subselect).
		# Currently we don't support these, but let's at least tell the
		# user that
		#
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "("):
			(token, token_upper) = this.peekNextToken(tokens, 2)
		if (token_upper == "SELECT"):
			this.die("Derived table expressions are not supported in FROM clauses at "+tokens.getPosition())
		
		#
		# There's always at least a left hand table.
		#
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "("):
			this.assertNextTokenEquals(tokens, "(")
			left_table_expr = this.parseTableExpression(tokens, block)
			this.assertNextTokenEquals(tokens, ")")
		else:
			left_table_expr = this.parseTableNameExpression(tokens, block)
			
		joined_table_expr = this.parseJoinExpression(tokens, block, left_table_expr)
		if (joined_table_expr is not None):
			return joined_table_expr
			
		return left_table_expr

	#---------------------------------------------------------------------------
	# Parse a FROM clause in a SELECT, UPDATE or DELETE statement
	# "FROM" has been consumed. Returns nothing, mods are made directly to the
	# stmt parameter
	#
	# NOTE: Although TSQL allows you to rename a table just by specifying
	# a synonym after the table name, for ease of parsing we REQUIRE that the
	# optional AS keyword is used
	def parseFromClause(this, tokens, block, stmt):
		table_expr = this.parseTableExpression(tokens, block)
		
		stmt.setTableExpression(table_expr)
			
	#---------------------------------------------------------------------------
	# Parse a WHERE clause
	# "WHERE" has been consumed.
	def parseWhereClause(this, tokens, proc, select_stmt):
		cond_expr = this.parseBooleanScalarExpression(tokens, proc)
		select_stmt.setWhereConditional(cond_expr)

	#---------------------------------------------------------------------------
	# Parse a HAVING clause
	# "HAVING" has been consumed.
	def parseHavingClause(this, tokens, proc, select_stmt):
		cond_expr = this.parseBooleanScalarExpression(tokens, proc)
		select_stmt.setHavingConditional(cond_expr)

	#---------------------------------------------------------------------------
	# Parse a comma separated list of column statements with optional
	# [ASC|DESC] specifiers
	# Returns a list of tuples: [column expression, ("ASC"|"DESC")]
	def parseOrderByColumnList(this, tokens, block, union_query):
		cols = []
		while(1):
			col_expr = this.parseScalarExpression(tokens, block)
			
			if (union_query == 1):
				# We require that position specifiers are used for UNION ORDER BY clauses
				if (not col_expr.isPositiveIntegerLiteral()):
					this.die("Column position in UNION ORDER BY clause must be a positive integer at "+tokens.getPosition())
			
			order = "ASC"			# Default to ASC for ORDER BY
			
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "ASC"):
				this.assertNextTokenEquals(tokens, "ASC")
				order = "ASC"
			elif (token_upper == "DESC"):
				this.assertNextTokenEquals(tokens, "DESC")
				order = "DESC"
			
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.assertNextTokenEquals(tokens, ",")				
			else:
				cols.append([col_expr, order])
				break
			cols.append([col_expr, order])
		return cols

	#---------------------------------------------------------------------------
	# Parse a ORDER BY clause in a SELECT statement
	# "ORDER BY" has been consumed.
	def parseOrderByClause(this, tokens, block, union_query=0):
		cols = this.parseOrderByColumnList(tokens, block, union_query)
		return cols

	#---------------------------------------------------------------------------
	# Parse a SET statement
	# "SET" has been consumed.
	def parseSetStatement(this, tokens, proc):
		flag_values = {"ON" : 1, "OFF" : 2}
	
		stmt = SQLServerObjects.SetStatement(proc)
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "NOCOUNT"):
			this.assertNextTokenEquals(tokens, "NOCOUNT")
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			if (flag_values.has_key(token_upper)):
				stmt.setSQLServerFlag("NOCOUNT", token_upper)
				this.addWarning(W_PORTABILITY, tokens, "SET NOCOUNT is only supported for Microsoft SQL Server, this statement will be ignored for other database platforms and the behaviour could be incorrect.")

		elif (token_upper == "ROWCOUNT"):
			this.assertNextTokenEquals(tokens, "ROWCOUNT")
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			if (token_upper <> "0"):
				this.die("The TSQLParser only supports the use of the SET ROWCOUNT operation with a parameter of 0. This is due to the SET ROWCOUNT operation only being supported for Microsoft SQL Server. At " + tokens.getPosition())
			stmt.setSQLServerFlag("ROWCOUNT", token_upper)
			this.addWarning(W_PORTABILITY, tokens, "SET ROWCOUNT is only supported for Microsoft SQL Server, this statement will be ignored for other database platforms and the behaviour could be incorrect. Please note that should this statement have been added subsequent to a DELETE TOP statement, it must be removed.")

		elif (token_upper == "XACT_ABORT"):
			this.assertNextTokenEquals(tokens, "XACT_ABORT")
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			if (flag_values.has_key(token_upper)):
				stmt.setSQLServerFlag("XACT_ABORT", token_upper)
				if (token_upper == "ON"):
					proc.setXactAbort(True)
				else:
					proc.setXactAbort(False)
					this.addWarning(W_PORTABILITY, tokens, "SET XACT_ABORT OFF is only supported for Microsoft SQL Server, this statement will be ignored for other database platforms and the behaviour could be incorrect.")

		elif (token_upper == "IMPLICIT_TRANSACTIONS"):
			this.assertNextTokenEquals(tokens, "IMPLICIT_TRANSACTIONS")
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			if (flag_values.has_key(token_upper)):
				stmt.setSQLServerFlag("IMPLICIT_TRANSACTIONS", token_upper)
				this.addWarning(W_PORTABILITY, tokens, "SET IMPLICIT TRANSACTIONS is only supported for Microsoft SQL Server, this statement will be ignored for other database platforms and the behaviour could be incorrect.")
		else:
			stmts = this.parseAssignmentList(tokens, proc, 1)
			stmt.setAssignmentList(stmts)
			if (stmts[0][1].isSelectStatement()):
				this.addWarning(W_PORTABILITY, tokens, "Assignment from sub-select (SET @var = SELECT...), rather use SELECT @var = ...")
				
		return stmt

	#---------------------------------------------------------------------------
	# Parse a sub SELECT statement
	# "SELECT" has been consumed.
	def parseSubSelectStatement(this, tokens, block):
		# Check for a sub-select. This makes these allowable in
		# more places than is actually legal but we're not validating.
		# We assume valid input
		stmt = this.parseSelectStatement(tokens, block)
		if (stmt.shouldLimitRowCount()):
			# We don't support sub-select's using TOP n
				this.addWarning(W_PORTABILITY, tokens, "Subselect statements may not use TOP n to limit the returned row count")

		(token,token_upper) = this.peekNextToken(tokens)
		if (token_upper == "UNION"):
				this.assertNextTokenEquals(tokens, "UNION")
				stmt = this.parseUnionStatement(tokens, block, stmt)
		
		operand = SQLServerObjects.SelectOperand(stmt)

		# DB2 does not allow isolation level changes in subqueries
		# So we can't render the NOLOCK and HOLDLOCK equivalents for subqueries
		if (operand.usesNonPortableTableHints()):
			this.addWarning(W_PORTABILITY, tokens, "SELECT statement with table hint passed to subquery. The table hint equivalent will not be rendered for DB2. If possible, move the subquery out of the SELECT statement.") 

		return operand

	#---------------------------------------------------------------------------
	# Parse a SELECT statement
	# "SELECT" has been consumed.
	def parseSelectStatement(this, tokens, proc):
		this.swallowComments(tokens)
		
		distinct = 0
		limit_rows = None
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "DISTINCT"):
			this.assertNextTokenEquals(tokens, "DISTINCT")
			distinct = 1
			this.swallowComments(tokens)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "TOP"):
			this.assertNextTokenEquals(tokens, "TOP")
			this.assertNextTokenIsInt(tokens)
			(limit, limit_upper) = this.getNextTokenNotEOF(tokens)
			limit_rows = int(limit)

		# Decide if this involves variable assignments (SQL92 SELECT INTO statement)
		# or not (SQL92 SELECT statement)
		(token, token_upper) = this.peekNextToken(tokens)
		first_expr = None
		if (token_upper[0] == "@"):
			if (token_upper[1] == "@"):
				# This is a special variable, logically equivalent to a column, so
				# this is a plain SELECT
				stmt = SQLServerObjects.SelectStatement(proc, distinct, limit_rows)
			else:
				# We have a variable, this _might_ be a SELECT INTO. It might also
				# be a 'SELECT @var' statement returning a resultset. So we need to
				# peek ahead two tokens to check for an '='.
				(eq_test, eq_test_upper) = this.peekNextToken(tokens, 2)
				if (eq_test_upper == "="):
					stmt = SQLServerObjects.SelectIntoStatement(proc, distinct, limit_rows)
				else:
					stmt = SQLServerObjects.SelectStatement(proc, distinct, limit_rows)
		else:
			# This is a column, so this is a plain SELECT
			stmt = SQLServerObjects.SelectStatement(proc, distinct, limit_rows)

		if (isinstance(stmt, SQLServerObjects.SelectIntoStatement)):
			var_expr_list = this.parseAssignmentList(tokens, proc, 1)
			stmt.setAssignmentList(var_expr_list)
		else:
			aliased_expr_list = this.parseAliasedScalarExpressionList(tokens, proc)
		
			# DB2 doesn't like NULL literal values in SELECT column lists
			# because it can't determine the type.
			for pair in aliased_expr_list:
				expr = pair[0]
				if (expr.isLiteralValue("NULL")):
					this.addWarning(W_PORTABILITY, tokens, "Avoid NULL literals in SELECT column lists (CAST them or use local variables)")
			
			stmt.setAliasedSourceExprList(aliased_expr_list)
			
		this.swallowComments(tokens)
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "INTO"):
			this.assertNextTokenEquals(tokens, "INTO")
			this.die("Unsupported construct (SELECT INTO table). Replace with INSERT INTO table SELECT. At "+tokens.getPosition())

		this.swallowComments(tokens)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "FROM"):
			this.assertNextTokenEquals(tokens, "FROM")
			this.parseFromClause(tokens, proc, stmt)

		this.swallowComments(tokens)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "WHERE"):
			this.assertNextTokenEquals(tokens, "WHERE")
			this.parseWhereClause(tokens, proc, stmt)

		this.swallowComments(tokens)

		# Check for GROUP BY here because GROUP and ORDER clauses can be in any order
		found_group_by = False
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "GROUP"):
			this.assertNextTokenEquals(tokens, "GROUP")
			this.assertNextTokenEquals(tokens, "BY")
			col_expr_list = this.parseGroupByColumnList(tokens, proc)
			stmt.setGroupByColumns(col_expr_list)
			found_group_by = True
			
		this.swallowComments(tokens)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "ORDER"):
			this.assertNextTokenEquals(tokens, "ORDER")
			this.assertNextTokenEquals(tokens, "BY")
			cols = this.parseOrderByClause(tokens, proc)
			stmt.setOrderByColumns(cols)

		this.swallowComments(tokens)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "GROUP"):
			if (found_group_by):
				this.die("Found a duplicate GROUP clause is SELECT statement!  At "+tokens.getPosition())
			this.assertNextTokenEquals(tokens, "GROUP")
			this.assertNextTokenEquals(tokens, "BY")
			col_expr_list = this.parseGroupByColumnList(tokens, proc)
			stmt.setGroupByColumns(col_expr_list)

		this.swallowComments(tokens)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "HAVING"):
			this.assertNextTokenEquals(tokens, "HAVING")
			this.parseHavingClause(tokens, proc, stmt)
	
		return stmt	
		
	#---------------------------------------------------------------------------
	# Parse a DELETE statement
	# "DELETE" has been consumed.
	def parseDeleteStatement(this, tokens, proc):
		stmt = SQLServerObjects.DeleteStatement(proc)
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "TOP"):
			this.assertNextTokenEquals(tokens, "TOP")
			this.assertNextTokenEquals(tokens, "(")
			this.assertNextTokenIsInt(tokens)
			(limit, limit_upper) = this.getNextTokenNotEOF(tokens)
			limit_rows = int(limit)
			stmt.setLimitRowCount(limit_rows)
			this.assertNextTokenEquals(tokens, ")")

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "FROM"):
			this.assertNextTokenEquals(tokens, "FROM")
		else:
			(token2, token2_upper) = this.peekNextToken(tokens,2)
			if(token2_upper == "FROM"):
				this.die("Non-portable SQLServer specific syntax for DELETE statement: " +
				"DELETE <table_name> FROM <table_name>." +
				" Recommendation: Consider rewriting this statment using a sub-select e.g " +
				" DELETE FROM <table> WHERE <condition> IN (SELECT .. FROM )"+tokens.getPosition())

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "TABLE"):
			this.assertNextTokenEquals(tokens, "TABLE")

		this.parseFromClause(tokens, proc, stmt)

		if (stmt.getTableExpression() is not None):
			if (stmt.getTableExpression().requiresUpdateLock()):
				this.addWarning(W_PORTABILITY, tokens, "The table hint UPDLOCK is ignored for DELETE statements.")

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "WHERE"):
			this.assertNextTokenEquals(tokens, "WHERE")
			this.parseWhereClause(tokens, proc, stmt)
			
		stmt.resolveIfDeleteUsingCursor()
			
		return stmt	

	#---------------------------------------------------------------------------
	# Parse an UPDATE statement
	# "UPDATE" has been consumed.
	def parseUpdateStatement(this, tokens, proc):
		stmt = SQLServerObjects.UpdateStatement(proc)

		table_expr = this.parseTableNameExpression(tokens, proc)
		stmt.setTableExpression(table_expr)
		
		if (table_expr is not None):
			if (table_expr.requiresUpdateLock()):
				this.addWarning(W_PORTABILITY, tokens, "The table hint UPDLOCK is ignored for UPDATE statements.")

		this.assertNextTokenEquals(tokens, "SET")
		col_expr_list = this.parseAssignmentList(tokens, proc, 0)
		stmt.setAssignmentList(col_expr_list)
			
		this.swallowComments(tokens)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "FROM"):
			this.die("Non-portable SQLServer specific syntax for UPDATE statement: " +
				"UPDATE <table_name> SET ... FROM <other_table_name>." +
				" Recommendation: Consider rewriting this statment using a sub-select e.g " +
				" UPDATE <table> SET ... WHERE <condition> IN (SELECT .. FROM )"+tokens.getPosition())
	
		if (token_upper == "WHERE"):
			this.assertNextTokenEquals(tokens, "WHERE")
			this.parseWhereClause(tokens, proc, stmt)
		
		stmt.resolveIfUpdateUsingCursor()

		return stmt	
		
	#---------------------------------------------------------------------------
	# Parse an INSERT statement
	# "INSERT" has been consumed.
	def parseInsertStatement(this, tokens, proc):
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "INTO"):
			this.assertNextTokenEquals(tokens, "INTO")
		
		stmt = SQLServerObjects.InsertStatement(proc)

		table_expr = this.parseTableNameExpression(tokens, proc)
		stmt.setTableExpression(table_expr)
		
		if (table_expr is not None):
			if (table_expr.requiresUpdateLock()):
				this.addWarning(W_PORTABILITY, tokens, "The table hint UPDLOCK is ignored for INSERT statements.")
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "("):
			# Column specifier list
			this.assertNextTokenEquals(tokens, "(")
			col_list = this.parseColumnList(tokens)
			stmt.setColumnNames(col_list)
			this.assertNextTokenEquals(tokens, ")")
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "SELECT"):
			# INSERT INTO table SELECT
			this.assertNextTokenEquals(tokens, "SELECT")		# Consume the 'SELECT'
			sel_stmt = this.parseSelectStatement(tokens, proc)
			stmt.setSelectStatement(sel_stmt)
			if (table_expr is not None):
				if (table_expr.requiresHoldLock()):
					this.addWarning(W_PORTABILITY, tokens, "The table hint HOLDLOCK is not supported for INSERT .. SELECT statements in DB2, and the table hint will be ignored for DB2 during conversion.")
		else:
			this.assertNextTokenEquals(tokens, "VALUES")
			this.assertNextTokenEquals(tokens, "(")
			expr_list = this.parseScalarExpressionList(tokens, proc)
			values = SQLServerObjects.OperandList(expr_list, 1)
			stmt.setValues(values)
			this.assertNextTokenEquals(tokens, ")")
			
		return stmt	
		
		#---------------------------------------------------------------------------
	# Parse an IF statement
	# "IF" has been consumed.
	def parseIfStatement(this, tokens, outer_block, parse_if_only=False):
		if_block = SQLServerObjects.IfStatement(outer_block)

		#
		# Pick out the conditional in the opening IF statement
		#
		cond_expr = this.parseBooleanScalarExpression(tokens, outer_block)
		if_block.setConditional(cond_expr)
		
		#
		# Parse the body of the IF statement
		#
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "BEGIN"):
			this.assertNextTokenEquals(tokens, "BEGIN")
			this.parseCompoundBlock(tokens, if_block)
		else:
			# Limit the number of statements to 1
			this.parseCompoundBlock(tokens, if_block, 1)
		
		last_comment = None
		if (not parse_if_only):
			#
			# Check for ELSE blocks (this includes both ELSE IF and final ELSE blocks
			#
			while(1):
				(token, token_upper) = this.peekNextToken(tokens)
				last_comment = None
				
				if (tokens.isComment(token_upper)):
					# dont support block comments
					if(token_upper.startswith('/*')):
							this.addWarning(W_GENERIC, tokens,"Block style comments (/* the comment */) are not supported, replace with line comments '--' ")
					else:	
						last_comment = SQLServerObjects.Comment(string.strip(token))
					this.getNextTokenNotEOF(tokens)
					(token, token_upper) = this.peekNextToken(tokens)
				
				if (token_upper == "ELSE"):
					this.assertNextTokenEquals(tokens, "ELSE")
	
					this.swallowComments(tokens)
					
					(token, token_upper) = this.peekNextToken(tokens)
					if (token_upper == "IF"):
						#
						# ELSE IF block. Parse just the IF (no following ELSE blocks) recursively as an IF
						#
						this.assertNextTokenEquals(tokens, "IF")
						else_if_block = this.parseIfStatement(tokens, outer_block, parse_if_only=True)[0]
						if_block.addElseIfBlock(else_if_block)
						if (last_comment is not None):
							else_if_block.insertStatement(last_comment)
					else:
						else_block = SQLServerObjects.IfStatement(outer_block)
						if (last_comment is not None):
							else_block.addStatement(last_comment)
						(token, token_upper) = this.peekNextToken(tokens)
						if (token_upper == "BEGIN"):
							this.assertNextTokenEquals(tokens, "BEGIN")
							this.parseCompoundBlock(tokens, else_block)
						else:
							# Limit the number of statements to 1
							this.parseCompoundBlock(tokens, else_block, 1)
						# Note that we haven't set a conditional for the else_block
						if_block.addElseIfBlock(else_block)
				else:
					break
			
			this.resolution_queue.append(if_block)
					
		return [if_block, last_comment]		# Horrible hack, last_comment might be null	
	
	#---------------------------------------------------------------------------
	# Parse a WHILE statement
	# "WHILE" has been consumed.
	def parseWhileStatement(this, tokens, outer_block):
		while_block = SQLServerObjects.WhileStatement(outer_block)

		#
		# Parse the conditional statement for the WHILE statement
		#
		cond_expr = this.parseBooleanScalarExpression(tokens, outer_block)
		while_block.setConditional(cond_expr)		

		#
		# Parse the body of the WHILE statement
		#
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "BEGIN"):
			this.assertNextTokenEquals(tokens, "BEGIN")
			this.parseCompoundBlock(tokens, while_block)
		else:
			# Limit the number of statements to 1
			this.parseCompoundBlock(tokens, while_block, 1)
		
		return while_block

	#---------------------------------------------------------------------------
	# Parse a RETURN statement
	# "RETURN" has been consumed.
	def parseReturnStatement(this, tokens, outer_block):
		expr = None
		(token, token_upper) = this.peekNextToken(tokens)
		if ((token_upper not in TSQL_STATEMENTS) and (not tokens.isComment(token_upper))):
			expr = this.parseScalarExpression(tokens, outer_block)
		return_stmt = SQLServerObjects.ReturnStatement(expr)
		return return_stmt

	#---------------------------------------------------------------------------
	# Parse a BREAK statement
	# "BREAK" has been consumed.
	def parseBreakStatement(this, outer_block):
		break_stmt = SQLServerObjects.BreakStatement()
	
		#for DB2 we need to set the label for the while loop	
		label_name = outer_block.setLabelName()

		break_stmt.setLabelName(label_name)
		return break_stmt;

	#---------------------------------------------------------------------------
	# Parse a CONTINUE statement
	# "CONTINUE" has been consumed.
	def parseContinueStatement(this, outer_block):
		continue_stmt = SQLServerObjects.ContinueStatement()
	
		#for DB2 we need to set the label for the while loop	
		label_name = outer_block.setLabelName()

		continue_stmt.setLabelName(label_name)
		return continue_stmt;

	#---------------------------------------------------------------------------
	# Parse a single parameter for an EXEC statement in one of the following forms:
	#		<scalar expression>
	#		@param = <scalar expression>
	#		<variable expression> OUTPUT
	#		<variable expression> OUT
	#		@param = <scalar expression> OUTPUT
	#		@param = <scalar expression> OUT
	#		@param = <scalar expression> DEFAULT
	def parseExecParameter(this, tokens, block):
		param_name = None
		param_expr = None
		param_is_output = None
		param_is_default = None
		
		(token, token_upper) = this.peekNextToken(tokens)
		(token2, token2_upper) = this.peekNextToken(tokens, 2)
		if ((token2 is not None) and (token2[0] == "=")):
			#
			# We assume we have '@param_name = <expr>'
			#
			this.addWarning(W_PORTABILITY, tokens,"We do not support named parameters when calling a stored proc, please review") 
			this.getNextTokenNotEOF(tokens)
			this.assertNextTokenEquals(tokens, "=")
			param_name = token

		param_expr = this.parseScalarExpression(tokens, block, parsing_unary_operator_value=False, parsing_exec_statement=True)
		
		if (param_expr.isFunctionCall(token_upper)):
			this.addWarning(W_PORTABILITY, tokens, "DB2400 does not support function calls as parameters to stored procedures")
	
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "OUTPUT"):
			this.assertNextTokenEquals(tokens, "OUTPUT")
			param_is_output = 1
		elif (token_upper == "OUT"):
			this.assertNextTokenEquals(tokens, "OUT")
			param_is_output = 1

		if (param_is_output == 1):
			if ((param_name is None) and (param_expr.isVariable() == 0)):
				this.die("Stored proc parameters passed using OUTPUT/OUT must be variables: "+
					param_expr.toTSQLString()+" is not a variable: at "+tokens.getPosition()) 

			variable = param_expr.getRoot().getVariable()
			block.flagVariableAsLValue(variable)
			block.noteLValueUsage(variable.getName())
		else:
			if (param_expr.isVariable() == 1):
				variable = param_expr.getRoot().getVariable()
				if (isinstance(variable, SQLServerObjects.ParameterVariable)):
					variable.flagAsRValue()
				block.noteRValueUsage(variable.getName())

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "DEFAULT"):
			this.assertNextTokenEquals(tokens, "DEFAULT")
			param_is_default = 1
		
		param = SQLServerObjects.ExecProcParameter(param_name, param_expr, param_is_output, param_is_default)
		
		return param

	#---------------------------------------------------------------------------
	# Parse a list of parameters for an EXEC statement.
	def parseExecParameterList(this, tokens, block):
		params = []
		while(1):
			this.swallowComments(tokens)

			param = this.parseExecParameter(tokens, block)
			params.append(param)
			
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.assertNextTokenEquals(tokens, ",")
			else:
				break

		this.swallowComments(tokens)

		return params

	#---------------------------------------------------------------------------
	# Parse an EXEC(str) statement (EXECUTE IMMEDIATE)
	# "EXEC" has been consumed.
	def parseExecImmediateStatement(this, tokens, outer_block):
		proc = outer_block.getProc()
		proc.setHasExecImmediate()

		this.assertNextTokenEquals(tokens, "(")
		expr = this.parseScalarExpression(tokens, outer_block)
		this.assertNextTokenEquals(tokens, ")")
		
		sql_constructed_locally = True
		if (expr.isVariable()):
			variable = expr.getRoot().getVariable()
			if (variable.isUsedAsOutputParameter()):
				# If the EXEC() statement is being passed a single variable
				# and the variable was passed to a proc in this proc as an OUTPUT
				# parameter then we assume it was initialized using the recommended
				#    EXEC setup_sql @sqlstr OUTPUT
				#    EXEC(@sqlstr)
				# pattern, so we supress the warning below.
				#
				# This introduces a small 'hole' in the parser, since it means
				# adding a level of indirection when constructing dynamic SQL will
				# suppress the warning below, but this is a cost-benefit trade-off.
				sql_constructed_locally = False
				
		exec_stmt = SQLServerObjects.ExecImmediateStatement(expr, proc)
		
		if ((not this.trust_exec_imm_stmts) and (sql_constructed_locally)):
			this.addWarning(W_PORTABILITY, tokens, " EXECUTE IMMEDIATE statement needs to be checked manually as automatic conversion cannot ensure correctness")

		return exec_stmt

	#---------------------------------------------------------------------------
	# Parse an EXEC statement
	# "EXEC" has been consumed.
	def parseExecStatement(this, tokens, block):
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "("):
			# EXEC dynamic sql
			return this.parseExecImmediateStatement(tokens, block)
			
		# Snapshot the usage map for variables in this proc
		# before evaluating the EXEC. That ensures that we
		# can check if variables passed as parameters to the proc
		# were referenced in any way before the EXEC statement.
		pre_exec_parameter_usage_map = block.getProc().getParameterUsageMap().copy()
		
		return_variable = None
		is_dynamic = False;
		(token, token_upper) = this.getNextTokenNotEOF(tokens)
		token = this.stripStatementTerminator(token)
		token_upper = this.stripStatementTerminator(token_upper)
		if (token_upper[0] == '@'):
			(token2, token2_upper) = this.peekNextToken(tokens)
			if (token2_upper == "="):
				this.getNextTokenNotEOF(tokens)
				return_variable = token
				(proc_name, proc_name_upper) = this.getNextTokenNotEOF(tokens)
				if (proc_name[0] == '@'):
					this.die("Dynamic procedure calls with return values are not supported, at "+tokens.getPosition())

				if (proc_name_upper == QUALIFY_FUNCTION):
					proc_name = this.parseQualifiedNameFunction(tokens)
				else:
					proc_name = SQLServerObjects.QualifiedObject(None, proc_name)
			else:
				# The proc name is a variable. We support this with a few
				# restrictions. We'll check those restrictions after we've
				# made it through parsing this EXEC statement.
				proc_name = token
				proc_name_var = block.getVariableByName(proc_name[1:])
				
				if (proc_name_var.getDataType().getType() != SQLServerObjects.EXPRESSION_TYPE_STRING):
					this.die("Dynamic proc name variable must be a string '"+proc_name+"' at "+tokens.getPosition())
				max_len = TSQLParserTools.IDENTIFIER_LIMITS[TSQLParserTools.ID_TYPE_PROC]
				if (proc_name_var.getDataType().getTSQLTypeSize()[0] > max_len):
					this.addWarning(W_PORTABILITY, tokens, "Dynamic proc name variable size exceeds "+str(max_len)+" chars")
				
				is_dynamic = True
		else:
			proc_name = token
			proc_name_upper = token.upper()

			if (proc_name_upper == QUALIFY_FUNCTION):
				proc_name = this.parseQualifiedNameFunction(tokens)
			else:
				proc_name = SQLServerObjects.QualifiedObject(None, proc_name)

		if (is_dynamic):
			exec_stmt = SQLServerObjects.ExecDynamicProcStatement(proc_name_var, block)
			proc = block.getProc()
			proc.setHasExecPrepared()
		else:
			if (proc_name.getObject().upper() == "SP_EXECUTESQL"):
				#
				# Converting this isn't really feasible ... 
				#
				this.die("Parameterized dynamic SQL using sp_executesql is not supported, at "+tokens.getPosition())
		
			exec_stmt = SQLServerObjects.ExecProcStatement(proc_name, return_variable, block)
		
		this.resolution_queue.append(exec_stmt)
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token is not None):
			if ((token_upper not in TSQL_STATEMENTS) and (not tokens.isComment(token_upper))):
				exec_params = this.parseExecParameterList(tokens, block)
				
				if (is_dynamic):
					# Validate that the parameter list is acceptable
					for param in exec_params:
						expr = param.getExpr()
						# Must be a variable
						if (not expr.isVariable()):
							this.die("Dynamic proc parameters must be local variables, at "+tokens.getPosition())
						# Must be a string or numeric type
						if (expr.getType() not in [SQLServerObjects.EXPRESSION_TYPE_STRING, SQLServerObjects.EXPRESSION_TYPE_NUMERIC]):
							this.die("Dynamic proc parameters must be of string or numeric type ("+expr.toTSQLString()+"), at "+tokens.getPosition())
						if (param.isDefaultParam()):
							this.die("Dynamic proc parameters may not use default values ("+expr.toTSQLString()+"), at "+tokens.getPosition())
	
				exec_stmt.setParameters(exec_params)
			
		return exec_stmt

	#---------------------------------------------------------------------------
	# Parse a (non-variable) cursor declaration
	# "DECLARE" has been consumed.
	def parseCursorDeclaration(this, tokens, block):
		(cursor_name, cursor_name_upper) = this.getNextTokenNotEOF(tokens)
	
		this.checkIdentifier(tokens, cursor_name, TSQLParserTools.ID_TYPE_CURSOR)
			
		cursor = SQLServerObjects.Cursor(cursor_name, block)

		# need this variable to avoid mixing sql92 and tsql syntax	
		sql92 = 'false'	
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "INSENSITIVE"):
			this.assertNextTokenEquals(tokens, "INSENSITIVE")
			cursor.setAttrib("INSENSITIVE", 1)
			sql92 = 'true'
			
		(token, token_upper) = this.peekNextToken(tokens)		# SQL 92 syntax
		if (token_upper == "SCROLL"):
			this.assertNextTokenEquals(tokens, "SCROLL")
			cursor.setAttrib("SQL92_SCROLL", 1)
			sql92 = 'true'

		this.assertNextTokenEquals(tokens, "CURSOR")

		(token, token_upper) = this.peekNextToken(tokens)		# TSQL extended syntax
		if( token_upper == "LOCAL"):
			this.assertNextTokenEquals(tokens,"LOCAL")
			cursor.setAttrib("LOCAL",1)
		elif( token_upper == "GLOBAL"):
			this.assertNextTokenEquals(tokens,"GLOBAL")
			cursor.setAttrib("GLOBAL",1)
		elif( sql92 == 'false' ):
			cursor.setAttrib("LOCAL",1)
			this.addWarning(W_PORTABILITY, tokens,"No LOCAL or GLOBAL specified for cursor "+cursor_name+", so the parser will convert the cursor to a LOCAL cursor for consistency with DB2 and Oracle.")

		(token, token_upper) = this.peekNextToken(tokens)		# TSQL extended syntax
		if (token_upper == "SCROLL"):
			this.assertNextTokenEquals(tokens, "SCROLL")
			cursor.setAttrib("TSQL_SCROLL", 1)
		elif (token_upper == "FORWARD_ONLY"):
			this.assertNextTokenEquals(tokens, "FORWARD_ONLY")
			cursor.setAttrib("FORWARD_ONLY", 1)

		(token, token_upper) = this.peekNextToken(tokens)		# TSQL extended syntax
		if (token_upper == "FAST_FORWARD"):
			this.assertNextTokenEquals(tokens, "FAST_FORWARD")
			cursor.setAttrib("FAST_FORWARD", 1)
		elif (token_upper == "STATIC"):
			this.assertNextTokenEquals(tokens, "STATIC")
			cursor.setAttrib("STATIC", 1)
		elif (token_upper == "DYNAMIC"):
			this.assertNextTokenEquals(tokens, "DYNAMIC")
			cursor.setAttrib("DYNAMIC", 1)
		elif (token_upper == "KEYSET"):
			this.assertNextTokenEquals(tokens, "KEYSET")
			cursor.setAttrib("KEYSET", 1)

		(token, token_upper) = this.peekNextToken(tokens)		# TSQL extended syntax
		if (token_upper == "READ_ONLY"):
			this.assertNextTokenEquals(tokens, "READ_ONLY")
			cursor.setAttrib("READ_ONLY", 1)

		this.assertNextTokenEquals(tokens, "FOR")
		this.assertNextTokenEquals(tokens, "SELECT")
		
		sel_stmt = this.parseSelectStatement(tokens, block)
		cursor.setSelectStatement(sel_stmt)
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "FOR"):
			this.assertNextTokenEquals(tokens, "FOR")
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "READ"):
				this.assertNextTokenEquals(tokens, "READ")
				this.assertNextTokenEquals(tokens, "ONLY")
				cursor.setAttrib("READ ONLY", 1)
			elif (token_upper == "UPDATE"):
				this.assertNextTokenEquals(tokens, "UPDATE")
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper == "OF"):
					this.assertNextTokenEquals(tokens, "OF")
					cols = this.parseColumnList(tokens)
					cursor.setUpdateColumns(cols)
				else:
					cursor.setAttrib("UPDATE", 1)
		
		stmt = SQLServerObjects.DeclaredCursorDeclarationStatement(cursor)
		return stmt

	#---------------------------------------------------------------------------
	# Parse an OPEN cursor for a non-variable cursor
	# "OPEN" has been consumed.
	def parseOpenCursorStatement(this, tokens, block):
		(cursor_name, cursor_name_upper) = this.getNextTokenNotEOF(tokens)
		cursor = block.getDeclaredCursorByName(cursor_name)
		open_stmt = SQLServerObjects.OpenDeclaredCursorStatement(cursor)
		return open_stmt

	#---------------------------------------------------------------------------
	# Parse a CLOSE cursor for a non-variable cursor
	# "CLOSE" has been consumed.
	def parseCloseCursorStatement(this, tokens, block):
		(cursor_name, cursor_name_upper) = this.getNextTokenNotEOF(tokens)
		cursor = block.getDeclaredCursorByName(cursor_name)
		close_stmt = SQLServerObjects.CloseDeclaredCursorStatement(cursor)
		return close_stmt

	#---------------------------------------------------------------------------
	# Parse a DEALLOCATE cursor for a non-variable cursor
	# "DEALLOCATE" has been consumed.
	def parseDeallocateCursorStatement(this, tokens, block):
		(cursor_name, cursor_name_upper) = this.getNextTokenNotEOF(tokens)
		cursor = block.getDeclaredCursorByName(cursor_name)
		dealloc_stmt = SQLServerObjects.DeallocateDeclaredCursorStatement(cursor)
		return dealloc_stmt

	#---------------------------------------------------------------------------
	# Parse a FETCH statement
	# "FETCH" has been consumed.
	# Current support is limited to FETCH NEXT (NEXT may be implied)
	def parseFetchStatement(this, tokens, block):
		proc = block.getProc()
		proc.setUsesFETCH()
	
		(token, token_upper) = this.peekNextToken(tokens)
		pos = None
		if (token_upper == "NEXT"):
			this.assertNextTokenEquals(tokens, "NEXT")
			pos = "NEXT"
		elif (token_upper == "FIRST"):
			this.assertNextTokenEquals(tokens, "FIRST")
			pos = "FIRST"
			
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "FROM"):
			this.assertNextTokenEquals(tokens, "FROM")
		
		(cursor_name, cursor_name_upper) = this.getNextTokenNotEOF(tokens)
		if (cursor_name_upper[0] == "@"):
			print "FETCH FROM @cursor <--- implement"
			pass
		else:
			cursor = block.getDeclaredCursorByName(cursor_name)
		cursor = block.getDeclaredCursorByName(cursor_name)		
		fetch_stmt = SQLServerObjects.FetchStatement(block, cursor)

		if (pos is not None):
			fetch_stmt.setPosition(pos)

		this.assertNextTokenEquals(tokens, "INTO")
		
		vars = this.parseVariableList(tokens)
		fetch_stmt.setTargetVariables(vars)
		
		return fetch_stmt

	#---------------------------------------------------------------------------
	# Parse a BEGIN TRANSACTION statement
	# "BEGIN" has been consumed.
	def parseBeginTransactionStatement(this, tokens, block):
		this.assertNextTokenEquals(tokens, "TRANSACTION")
		(token, token_upper) = this.peekNextToken(tokens)
		if ((token_upper not in TSQL_STATEMENTS) and (not tokens.isComment(token_upper))):
			(tran_name, tran_name_upper) = this.getNextTokenNotEOF(tokens)
			tran_stmt = SQLServerObjects.BeginTransactionStatement(tran_name)
		else:
			tran_stmt = SQLServerObjects.BeginTransactionStatement()
		block.getProc().setExplicitTrans(True)
		return tran_stmt

	#---------------------------------------------------------------------------
	# Parse a ROLLBACK TRANSACTION statement
	# "ROLLBACK" has been consumed.
	def parseRollbackTransactionStatement(this, tokens, block):
		this.assertNextTokenEquals(tokens, "TRANSACTION")
		(token, token_upper) = this.peekNextToken(tokens)
		if ((token_upper not in TSQL_STATEMENTS) and (not tokens.isComment(token_upper))):
			(tran_name, tran_name_upper) = this.getNextTokenNotEOF(tokens)
			tran_stmt = SQLServerObjects.RollbackTransactionStatement(tran_name)
		else:
			tran_stmt = SQLServerObjects.RollbackTransactionStatement()
		return tran_stmt

	#---------------------------------------------------------------------------
	# Parse a COMMIT TRANSACTION statement
	# "COMMIT" has been consumed.
	def parseCommitTransactionStatement(this, tokens, block):
		(token, token_upper) = this.peekNextToken(tokens)
		# both COMMIT TRAN and COMMIT TRANSACTION are supported
		if(token_upper == "TRAN"):
			this.assertNextTokenEquals(tokens, "TRAN")
		else:
			this.assertNextTokenEquals(tokens, "TRANSACTION")
		
		(token, token_upper) = this.peekNextToken(tokens)
		if ((token_upper not in TSQL_STATEMENTS) and (not tokens.isComment(token_upper))):
			(tran_name, tran_name_upper) = this.getNextTokenNotEOF(tokens)
			tran_stmt = SQLServerObjects.CommitTransactionStatement(tran_name)
		else:
			tran_stmt = SQLServerObjects.CommitTransactionStatement()
		return tran_stmt

	#---------------------------------------------------------------------------
	# Parse a RAISERROR statement
	# "RAISERROR" has been consumed.
	def parseRaiseErrorStatement(this, tokens, block):
		this.assertNextTokenEquals(tokens, "(")
		
		msg_expr = this.parseScalarExpression(tokens, block)
		severity_expr = None
		state_expr = None
		
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == ","):
			this.assertNextTokenEquals(tokens, ",")
			severity_expr = this.parseScalarExpression(tokens, block)
			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.assertNextTokenEquals(tokens, ",")
				state_expr = this.parseScalarExpression(tokens, block)

		this.assertNextTokenEquals(tokens, ")")

		raiseerror_stmt = SQLServerObjects.RaiseErrorStatement(msg_expr, severity_expr, state_expr)

		return raiseerror_stmt

	#---------------------------------------------------------------------------
	# Parse a PRINT statement
	# "PRINT" has been consumed.
	def parsePrintStatement(this, tokens, block):
		msg_expr = this.parseScalarExpression(tokens, block)
		print_stmt = SQLServerObjects.PrintStatement(msg_expr)
		return print_stmt

	#---------------------------------------------------------------------------
	# Parse a WAITFOR statement
	# "WAITFOR" has been consumed.
	def parseWaitForStatement(this, tokens, block):
		waitfor_stmt = SQLServerObjects.WaitForStatement()
		
		(token, token_upper) = this.getNextTokenNotEOF(tokens)
		if (token_upper == "DELAY"):
			datetime_expr = this.parseScalarExpression(tokens, block)
			waitfor_stmt.setDelay(datetime_expr)
		elif (token_upper == "TIME"):
			datetime_expr = this.parseScalarExpression(tokens, block)
			waitfor_stmt.setTime(datetime_expr)
		else:
			this.die("Expected DELAY or TIME but found '"+token+"' at "+tokens.getPosition())

		return waitfor_stmt

	#---------------------------------------------------------------------------
	# Parse a TRUNCATE statement
	# "TRUNCATE" has been consumed.
	def parseTruncateStatement(this, tokens, block):
		stmt = None
		
		(token, token_upper) = this.getNextTokenNotEOF(tokens)
		if (token_upper == "TABLE"):
			(table_name, table_name_upper) = this.getNextTokenNotEOF(tokens)
			if(table_name[0] == '#'):
				this.die("TRUNCATE TABLE statement not supported for temporary tables " +
				"at " + tokens.getPosition())
			stmt = SQLServerObjects.TruncateTableStatement(table_name)
		else:
			this.die("Unknown object type for TRUNCATE statement: '"+token+"' at "+tokens.getPosition())
		
		return stmt

	#---------------------------------------------------------------------------
	# Parse a DROP statement
	# "DROP" has been consumed.
	def parseDropStatement(this, tokens, block):
		stmt = None
		
		(token, token_upper) = this.getNextTokenNotEOF(tokens)
		if (token_upper == "TABLE"):
			(table_name, table_name_upper) = this.getNextTokenNotEOF(tokens)
			stmt = SQLServerObjects.DropTableStatement(table_name)
		elif (token_upper == "VIEW"):
			(view_name, view_name_upper) = this.getNextTokenNotEOF(tokens)
			stmt = SQLServerObjects.DropViewStatement(view_name)
		else:
			this.die("Unknown object type for DROP statement: '"+token+"' at "+tokens.getPosition())
		
		return stmt

	#---------------------------------------------------------------------------
	# Parse a (SELECT) UNION (SELECT) ... statement
	# if first_stmt is None then "(" has been consumed.
	# if first_stmt is not None then "UNION" has been consumed
	def parseUnionStatement(this, tokens, block, first_stmt=None):
		if (first_stmt is None):
			this.assertNextTokenEquals(tokens, "SELECT")
			select_stmt = this.parseSelectStatement(tokens, block)
			this.assertNextTokenEquals(tokens, ")")

			# There must be at least one UNION statement here, and the
			# loop will ensure we get a second SELECT at least
			this.assertNextTokenEquals(tokens, "UNION")
		else:
			select_stmt = first_stmt

		operand = SQLServerObjects.SelectOperand(select_stmt)
		# DB2 does not allow isolation level changes in subqueries
		# So we can't render the NOLOCK and HOLDLOCK equivalents for subqueries
		if (operand.usesNonPortableTableHints()):
			this.addWarning(W_PORTABILITY, tokens, "SELECT statement with table hint passed to subquery of UNION statement. The table hint equivalent will not be rendered for DB2.") 

		(token, token_upper) = this.peekNextToken(tokens)
		all_rows = False
		if (token_upper == "ALL"):
			this.assertNextTokenEquals(tokens, "ALL")
			all_rows = True
		(token, token_upper) = this.peekNextToken(tokens)
		expect_closing_bracket = False
		if (token_upper == "("):
			expect_closing_bracket = True
			this.assertNextTokenEquals(tokens, "(")
		
		# Construct the UnionStatement and add the first
		# query to it
		stmt = SQLServerObjects.UnionStatement(block)
		stmt.addInitialSelectStatement(select_stmt)
			
		while(1):
			this.assertNextTokenEquals(tokens, "SELECT")
			select_stmt = this.parseSelectStatement(tokens, block)
	
			operand = SQLServerObjects.SelectOperand(select_stmt)
			# DB2 does not allow isolation level changes in subqueries
			# So we can't render the NOLOCK and HOLDLOCK equivalents for subqueries
			if (operand.usesNonPortableTableHints()):
				this.addWarning(W_PORTABILITY, tokens, "SELECT statement with table hint passed to subquery of UNION statement. The table hint equivalent will not be rendered for DB2.") 
		
			stmt.addSelectStatement(select_stmt, all_rows)
			if (expect_closing_bracket):
				this.assertNextTokenEquals(tokens, ")")

			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == "UNION"):
				this.assertNextTokenEquals(tokens, "UNION")
				(token, token_upper) = this.peekNextToken(tokens)
				all_rows = False
				if (token_upper == "ALL"):
					this.assertNextTokenEquals(tokens, "ALL")
					all_rows = True
					
				# Next expression, check if it's bracketed
				expect_closing_bracket = False
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper == "("):
					expect_closing_bracket = True
					this.assertNextTokenEquals(tokens, "(")
			else:
				break
	
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "ORDER"):
			this.parseUnionOrderByClause(tokens, block, stmt)	
		else:
			# if we have no brackets for the last select statement then we must 
			# ensure correct precedence by removing the ORDER BY clause from the
			# last SELECT and adding it to the UNION statment
			if (not expect_closing_bracket):
				order_by_clause = stmt.removeLastSelectOrderByClause()  
				if (order_by_clause is not None):	
					toks = TSQLLexer.TSQLLexer(order_by_clause.split(os.linesep))
					this.parseUnionOrderByClause(toks, block, stmt)
					
		return stmt


	#---------------------------------------------------------------------------
	def parseUnionOrderByClause(this, tokens, block, stmt):
		this.assertNextTokenEquals(tokens, "ORDER")
		this.assertNextTokenEquals(tokens, "BY")
		cols = this.parseOrderByClause(tokens, block, union_query=1)
		stmt.setOrderByColumns(cols)
	
	#---------------------------------------------------------------------------
	# Parse a GRANT statement as part of a procedure's body.
	# "GRANT" has been consumed.
	def parseGrantStatement(this, tokens, block):
		rights = this.parseGrantRights(tokens)
		
		(object_name, object_name_upper) = this.getNextTokenNotEOF(tokens)

		this.assertNextTokenEquals(tokens, "TO")
		(grantee, grantee_upper) = this.getNextTokenNotEOF(tokens)

		this.checkIdentifier(tokens, grantee, TSQLParserTools.ID_TYPE_USERNAME)

		object = None
		if (this.known_tables.has_key(object_name_upper)):
			object = this.known_tables[object_name_upper]
		elif (this.known_procs.has_key(object_name_upper)):
			object = this.known_procs[object_name_upper]
		elif (this.known_funcs.has_key(object_name_upper)):
			object = this.known_funcs[object_name_upper]
		elif (this.known_views.has_key(object_name_upper)):
			object = this.known_views[object_name_upper]
		else:
			this.die("GRANT statement for unknown object '"+object_name+"' at "+tokens.getPosition())

		stmt = SQLServerObjects.GrantStatement(rights, grantee, object)

		return stmt

	#---------------------------------------------------------------------------
	# Parse a compound block. This is a block of TSQL code surrounded by
	# a mandatory BEGIN END pair or a single TSQL statement.
	#
	# "BEGIN" has already been consumed.  Will read final "END".
	def parseCompoundBlock(this, tokens, block, max_statements=None):
		(token, token_upper) = this.getNextTokenNotEOF(tokens)
		
		if (token_upper == "END"):
			# Empty block
			return
		
		stmt = None
		last_stmt = None
		stmt_count = 0
		count_last_stmt = 0
		while(1):
			count_last_stmt = 1
			if (token_upper == "("):
				stmt = this.parseUnionStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "DECLARE"):
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper[0] == "@"):
					variables = this.parseVariableDeclaration(tokens)
					for variable in variables:
						block.addLocalVariable(variable)
				else:
					stmt = this.parseCursorDeclaration(tokens, block)
					block.addStatement(stmt)
			elif (token_upper == "OPEN"):
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper[0] == "@"):
					#variable = this.parseVariableDeclaration(tokens)
					#block.addVariable(variable)
					print "OPEN @cursor <--- implement"
					pass
				else:
					stmt = this.parseOpenCursorStatement(tokens, block)
					block.addStatement(stmt)
			elif (token_upper == "CLOSE"):
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper[0] == "@"):
					#variable = this.parseVariableDeclaration(tokens)
					#block.addVariable(variable)
					print "CLOSE @cursor <--- implement"
					pass
				else:
					stmt = this.parseCloseCursorStatement(tokens, block)
					block.addStatement(stmt)
			elif (token_upper == "DEALLOCATE"):
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper[0] == "@"):
					#variable = this.parseVariableDeclaration(tokens)
					#block.addVariable(variable)
					print "DEALLOCATE @cursor <--- implement"
					pass
				else:
					stmt = this.parseDeallocateCursorStatement(tokens, block)
					block.addStatement(stmt)
			elif (token_upper == "FETCH"):
				stmt = this.parseFetchStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "RAISERROR"):
				stmt = this.parseRaiseErrorStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "PRINT"):
				stmt = this.parsePrintStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "WAITFOR"):
				stmt = this.parseWaitForStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "ALTER"):
				this.die("DDL statements within stored procedures must be converted into dynamic sql calls: '"+block.getProcName()+"' at "+tokens.getPosition())
			elif (token_upper == "CREATE"):
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper == "TABLE"):
					this.assertNextTokenEquals(tokens, "TABLE")
					(token, token_upper) = this.peekNextToken(tokens)
					if( token_upper[0] == "#" ):
						stmt = this.parseCreateTable(tokens)
						block.addStatement(stmt)
					else:
						this.die("DDL statements within stored procedures must be converted into dynamic sql calls: '"+block.getProcName()+"' at "+tokens.getPosition())
				else:
					this.die("DDL statements within stored procedures must be converted into dynamic sql calls: '"+block.getProcName()+"' at "+tokens.getPosition())
			elif (token_upper == "SELECT"):
				stmt = this.parseSelectStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "DELETE"):
				stmt = this.parseDeleteStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "UPDATE"):
				stmt = this.parseUpdateStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "INSERT"):
				stmt = this.parseInsertStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "IF"):
				stmts = this.parseIfStatement(tokens, block)
				for stmt in stmts:
					if (stmt is not None):
						block.addStatement(stmt)
			elif (token_upper == "WHILE"):
				stmt = this.parseWhileStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "RETURN"):
				stmt = this.parseReturnStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "BREAK"):
				stmt = this.parseBreakStatement(block)
				block.addStatement(stmt)
			elif (token_upper == "CONTINUE"):
				stmt = this.parseContinueStatement(block)
				block.addStatement(stmt)
			elif ((token_upper == "EXEC") or (token_upper == "EXECUTE")):
				stmt = this.parseExecStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "SET"):
				stmt = this.parseSetStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "ROLLBACK"):
				stmt = this.parseRollbackTransactionStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "COMMIT"):
				stmt = this.parseCommitTransactionStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "TRUNCATE"):
				stmt = this.parseTruncateStatement(tokens, block)
				block.addStatement(stmt)
				this.addWarning(W_PORTABILITY, None, "TRUNCATE will be converted to an administrative command on DB2. This will use IMPORT FROM and REPLACE to empty the table. " +
					"Ensure that the user executing the command has sufficient permissions on the target table.\nAlthough DB2 9.7 has a TRUNCATE TABLE statement, that statement must be the first in the unit of work. " +
					" If TRUNCATE on DB2 is required, rewrite the TSQL as platform-specific SQL.")
			elif (token_upper == "DROP"):
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper == "TABLE"):
					(token, token_upper) = this.peekNextToken(tokens,2)
					if( token_upper[0] == "#" ):
						stmt = this.parseDropStatement(tokens,block)
						block.addStatement(stmt)
					else:
						this.die("DDL statements within stored procedures must be converted into dynamic sql calls: '"+block.getProcName()+"' at "+tokens.getPosition())
				else:
					this.die("DDL statements within stored procedures must be converted into dynamic sql calls: '"+block.getProcName()+"' at "+tokens.getPosition())
			elif (token_upper == "GRANT"):
				stmt = this.parseGrantStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "BEGIN"):
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper == "TRANSACTION"):
					stmt = this.parseBeginTransactionStatement(tokens, block)
					block.addStatement(stmt)
				else:
					sub_block = SQLServerObjects.SQLBlock(block)
					this.parseCompoundBlock(tokens, sub_block)
					block.addStatement(sub_block)
			elif ((token_upper != "END") and (token_upper != "GO")):
				if (tokens.isComment(token_upper)):
					# dont support block comments
					if(token_upper.startswith('/*')):
						this.addWarning(W_GENERIC, tokens,"Block style comments (/* the comment */) are not supported, replace with line comments '--' ");	
					else:	
						block.addStatement(SQLServerObjects.Comment(string.strip(token)))
					count_last_stmt = 0
				elif (token[0] == '@'):
					this.die("<@var = EXEC ...> is not supported (use <EXEC @var =...> in '"+block.getProcName()+"' at "+tokens.getPosition())
					
					#ret_variable = block.getVariableByName(ret_variable)
					#this.assertNextTokenEquals(tokens, "=")
					#(token, token_upper) = this.getNextTokenNotEOF(tokens)
					#if ((token_upper == "EXEC") or (token_upper == "EXECUTE")):
					#	stmt = this.parseExecStatement(tokens, block)
					#	block.addStatement(stmt)					
					#else
					#	this.die("Expected EXEC or EXECUTE found '"+token+"' compound statement for '"+block.getProcName()+"' at "+tokens.getPosition())
				else:
					# Check for some special cases so we can at least issue sensible error messages
					if (token_upper == "UNION"):
						if (last_stmt is not None):
							if (isinstance(last_stmt, SQLServerObjects.SelectStatement) and not isinstance(last_stmt, SQLServerObjects.SelectIntoStatement)):
								stmt = this.parseUnionStatement(tokens, block, last_stmt)
								block.substituteStatement(last_stmt, stmt)
							# INSERT INTO ... SELECT ... UNION .... SELECT
							elif (isinstance(last_stmt, SQLServerObjects.InsertStatement) and last_stmt.hasSelectStatement()):
								stmt = this.parseUnionStatement(tokens,block, last_stmt.getSelectStatement())
								last_stmt.setSelectStatement(stmt)
							else:
								this.die("UNION operator encountered but previous statement was not a SELECT statement in '"+block.getProcName()+"' at "+tokens.getPosition())
						else:
							this.die("UNION operator encountered but no previous statement was found in '"+block.getProcName()+"' at "+tokens.getPosition())
					else:
						this.die("Unknown token '"+token+"' found in compound statement for '"+block.getProcName()+"' at "+tokens.getPosition())

			last_stmt = stmt

			if (max_statements is None):
				(token, token_upper) = this.getNextTokenNotEOF(tokens)
				if (token == ";"):
					# Swallow statement terminators
					(token, token_upper) = this.getNextTokenNotEOF(tokens)
				token = this.stripStatementTerminator(token)
				token_upper = this.stripStatementTerminator(token_upper)
				if ((token_upper == "END") or (token_upper == "GO")):
					this.swallowComments(tokens)
					break
			else:
				if (count_last_stmt == 1):
					stmt_count = stmt_count + 1
				if (stmt_count >= max_statements):
					break
				(token, token_upper) = this.getNextTokenNotEOF(tokens)
				if (token == ";"):
					# Swallow statement terminators
					(token, token_upper) = this.getNextTokenNotEOF(tokens)
      
      # Check whether the only statement in the block is a COMMIT TRANSACTION
      # statement. This is an error condition as it is not supported on DB2.
		if (block.getHasSingleCommitStatement()):
			this.addWarning(W_PORTABILITY, tokens, "COMMIT TRANSACTION statement as only statement in block not supported.")
      
	#---------------------------------------------------------------------------
	# Parse a standard procedure definition
	# "CREATE PROCEDURE" has already been read.  Will read final "END".
	def parseCreateProc(this, tokens):
		(proc_name, proc_name_upper) = this.getNextTokenNotEOF(tokens)		
		this.checkIdentifier(tokens, proc_name, TSQLParserTools.ID_TYPE_PROC)
		
		proc = SQLServerObjects.StoredProc(proc_name)
		
		if (proc_name_upper.startswith("SP_")):
			this.addWarning(W_GENERIC, tokens, "Stored procedure "+proc.getName()+" begins with 'sp_'. This will result in a performance hit as the master database will be checked first.")

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper != "AS"):
			# Stored procedure parameter list
			bracketed_params = 0
			if (token_upper == "("):
				# Consume the '(' and ')' surrounding the parameter list
				this.assertNextTokenEquals(tokens, "(")
				bracketed_params = 1
			variables = this.parseProcParameters(tokens, proc)
			for var in variables:
				proc.addParameter(var)
			if (bracketed_params == 1):
				# Consume the closing ')' after the parameter list
				this.assertNextTokenEquals(tokens, ")")

		this.swallowComments(tokens)
		
		# Move onto the body
		this.assertNextTokenEquals(tokens, "AS")
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "BEGIN"):
			this.assertNextTokenEquals(tokens, "BEGIN")
		this.parseCompoundBlock(tokens, proc)
		
		# Check this proc drops all temp tables it creates
		temp_tables = proc.getTempTables()
		for temp_table in temp_tables:
			if (not proc.isTempTableDropped(temp_table)):
				this.addWarning(W_GENERIC, tokens, "Procedure "+proc.getName()+" doesn't explicitly drop temp table "+temp_table)
		
		return proc

	#---------------------------------------------------------------------------
	# Parse a Function definition
	# "CREATE FUNCTION" has already been read.  Will read final "END".
	def parseCreateFunction(this, tokens):
		(func_name, func_name_upper) = this.getNextTokenNotEOF(tokens)		
		
		func = SQLServerObjects.Function(func_name)
		
		#we are interested in the name with dbo prefix removed
		this.checkIdentifier(tokens, func.pl_name, TSQLParserTools.ID_TYPE_FUNC)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper != "AS"):
			# function parameter list
			bracketed_params = 0
			if (token_upper == "("):
				# Consume the '(' and ')' surrounding the parameter list
				this.assertNextTokenEquals(tokens, "(")
				bracketed_params = 1
			variables = this.parseFuncParameters(tokens, func)
			for var in variables:
				func.addParameter(var)
			if (bracketed_params == 1):
				# Consume the closing ')' after the parameter list
				this.assertNextTokenEquals(tokens, ")")

		# return type RETURNS
		(token, token_upper) = this.peekNextToken(tokens)
		if(token_upper == "RETURNS"):
			this.assertNextTokenEquals(tokens,"RETURNS")		
			(return_type, return_size) = this.parseSQLType(tokens, OBJECT_TYPE_FUNC_RET)
			func.setReturnType(return_type,return_size)

		this.swallowComments(tokens)
			
		#optional AS
		(token,token_upper) = this.peekNextToken(tokens)
		if(token_upper == "AS"):
			this.assertNextTokenEquals(tokens,"AS")
	
		# Move onto the body
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "BEGIN"):
			this.assertNextTokenEquals(tokens, "BEGIN")
		this.parseCompoundBlock(tokens, func)
		
		return func
	#---------------------------------------------------------------------------
	# Parse a standard trigger definition
	# "CREATE TRIGGER" has already been read.  Will read final "END".
	def parseTrigger(this, tokens):
		(trigger_name, trigger_name_upper) = this.getNextTokenNotEOF(tokens)
		trigger = SQLServerObjects.Trigger(trigger_name)
		
		this.assertNextTokenEquals(tokens, "ON")
		(table_name, table_name_upper) = this.getNextTokenNotEOF(tokens)
		trigger.setTargetObject(table_name)

		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "FOR"):
			this.assertNextTokenEquals(tokens, "FOR")
			trigger.setType(SQLServerObjects.Trigger.TYPE_FOR)
		elif (token_upper == "AFTER"):
			this.assertNextTokenEquals(tokens, "AFTER")
			trigger.setType(SQLServerObjects.Trigger.TYPE_AFTER)
		elif (token_upper == "INSTEAD"):
			this.assertNextTokenEquals(tokens, "INSTEAD")
			this.assertNextTokenEquals(tokens, "OF")
			trigger.setType(SQLServerObjects.Trigger.TYPE_INSTEAD_OF)
		else:
			this.die("Expected FOR, AFTER or INSTEAD OF, found '"+token+"' at "+tokens.getPosition())

		#
		# Action list that fires this trigger
		#
		while(1):
			(action, action_upper) = this.getNextTokenNotEOF(tokens)
			if (action_upper not in ["INSERT", "UPDATE",	"DELETE"]):
				this.die("Expected INSERT, UPDATE or DELETE, found '"+token+"' at "+tokens.getPosition())
			trigger.addFiringAction(action)

			(token, token_upper) = this.peekNextToken(tokens)
			if (token_upper == ","):
				this.getNextTokenNotEOF(tokens)
			else:
				break
		
		# Move onto the body
		this.assertNextTokenEquals(tokens, "AS")
		(token, token_upper) = this.peekNextToken(tokens)
		if (token_upper == "BEGIN"):
			this.assertNextTokenEquals(tokens, "BEGIN")
		this.parseCompoundBlock(tokens, trigger)
		
		return trigger
		
	#---------------------------------------------------------------------------
	# Parse an independent statement. This caters for things like standalone
	# INSERT or EXEC statements.
	# The statement's first token has not yet been consumed.
	def parseIndependentStatement(this, tokens):
		block = SQLServerObjects.AnonymousBlock()
		
		(token, token_upper) = this.peekNextToken(tokens)
		while (token_upper in TSQL_ALLOWED_INDEPENDENT_STATEMENTS):
			#
			# Add statements to the anonymous block until we find one
			# that doesn't belong in an anonymous block. When this occurs
			# return the block we've built up (we won't have consumed the
			# token) and return. The main loop will come back in here if
			# the next statement is an independent statement.
			#
			(token, token_upper) = this.getNextTokenNotEOF(tokens)
			if ((token_upper == "EXEC") or (token_upper == "EXECUTE")):
				stmt = this.parseExecStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "DECLARE"):
				this.assertNextTokenIsVariable(tokens)
				variables = this.parseVariableDeclaration(tokens)
				for variable in variables:
					block.addLocalVariable(variable)
				stmt = None
			elif (token_upper == "SET"):
				stmt = this.parseSetStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "SELECT"):
				stmt = this.parseSelectStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "INSERT"):
				stmt = this.parseInsertStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "UPDATE"):
				stmt = this.parseUpdateStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "DELETE"):
				stmt = this.parseDeleteStatement(tokens, block)
				block.addStatement(stmt)
			elif (token_upper == "IF"):
				stmts = this.parseIfStatement(tokens, block)
				for stmt in stmts:
					if (stmt is not None):
						block.addStatement(stmt)
				this.addWarning(W_PORTABILITY, tokens, "IF statements are not supported outside of the body of a routine")
			else:
				this.die("Unexpected statement. Found '"+token+"' at "+tokens.getPosition())
			
			(token, token_upper) = this.peekNextToken(tokens)
			
		return block
			
	#---------------------------------------------------------------------------
	# Parse a "SQLDoc" comment. This is a block comment structured in the same
	# way as a JavaDoc comment.
	def parseSQLDocComment(this, comment):
		return SQLDoc.Doc(comment)
	
	#---------------------------------------------------------------------------
	def stashObject(this, tokens, omap, olist, otype, oname, object):
		oname = string.upper(oname)
		if (omap.has_key(oname)):
			this.addWarning(W_GENERIC, tokens, "Duplicate object "+oname+" (type "+otype+")")

		omap[oname] = object
		olist.append(object)

	#---------------------------------------------------------------------------
	def parseSQL(this, tokens):
		while tokens.hasMoreTokens():
			(token, token_upper) = this.peekNextToken(tokens)

			if (token_upper == "CREATE"):
				this.assertNextTokenEquals(tokens, "CREATE")
				(token, token_upper) = this.peekNextToken(tokens)
				if (token_upper == "TABLE"):
					this.assertNextTokenEquals(tokens, "TABLE")
					table = this.parseCreateTable(tokens)
					this.stashObject(tokens, this.known_tables, this.tables, "TABLE", table.getName(), table)
				elif (token_upper == "VIEW"):
					this.assertNextTokenEquals(tokens, "VIEW")
					view = this.parseCreateView(tokens)
					this.stashObject(tokens, this.known_views, this.views, "VIEW", view.getName(), view)
				elif (token_upper == "TRIGGER"):
					this.assertNextTokenEquals(tokens, "TRIGGER")
					trigger = this.parseTrigger(tokens)
					this.stashObject(tokens, this.known_triggers, this.triggers, "TRIGGER", trigger.getProcName(), trigger)
				elif (token_upper == "FUNCTION"):
					this.assertNextTokenEquals(tokens, "FUNCTION")
					func = this.parseCreateFunction(tokens)
					this.stashObject(tokens, this.known_funcs, this.funcs, "FUNCTION", func.getProcName(), func)
				elif (token_upper == "PROCEDURE"):
					this.assertNextTokenEquals(tokens, "PROCEDURE")
					proc = this.parseCreateProc(tokens)
					this.stashObject(tokens, this.known_procs, this.procs, "PROCEDURE", proc.getProcName(), proc)
					
					this.resolution_queue.append(proc)
						
					if (not proc.returnsConsistently()):
						this.addWarning(W_GENERIC, tokens, "Procedure "+proc.getProcName()+" does not use RETURN consistently")
					
					usage_map = proc.getParameterUsageMap()
					for parameter in proc.getParameters():
						var = proc.getVariableByName(parameter)
						if ((var.isInputOutputParam()) or (var.isOutputParam())):
							if (not usage_map.has_key(string.upper(parameter))):
								this.addWarning(W_GENERIC, tokens, "Possible unused/uninitialized OUTPUT parameter '"+parameter+"' found in procedure "+proc.getProcName())
				else:
					(token, token_upper) = this.peekNextToken(tokens)
					if (token_upper == "UNIQUE" or token_upper == "CLUSTERED" or token_upper == "NONCLUSTERED" or token_upper == "INDEX"):
						this.parseCreateIndex(tokens)	# This will retrieve and update the correct table object
			
				# We've just parsed a DDL 'CREATE' statement, which means if a SQLDoc was found we can now
				# discard it and hope we see another one.
				this.last_sql_doc = None
			elif (token_upper == "ALTER"):
				this.assertNextTokenEquals(tokens, "ALTER")
				(token, token_upper) = this.getNextTokenNotEOF(tokens)
				if (token_upper == "TABLE"):
					this.parseAlterTable(tokens)	# This will retrieve and update the correct table object
				else:
					this.die("Expected TABLE after ALTER token at "+tokens.getPosition())
			elif (token_upper == "GRANT"):
				this.assertNextTokenEquals(tokens, "GRANT")
				this.parseGrant(tokens)				# This will retrieve and update the correct table object
			elif (token_upper == "PRINT"):
				this.assertNextTokenEquals(tokens, "PRINT")
				(str) = this.parsePrint(tokens)
			elif (token_upper.lstrip().startswith("/**")):
				(token, token_upper) = this.getNextTokenNotEOF(tokens)
				this.last_sql_doc = this.parseSQLDocComment(token)
			else:
				if (token_upper in TSQL_ALLOWED_INDEPENDENT_STATEMENTS):
					stmt = this.parseIndependentStatement(tokens)
					if (stmt is not None):
						this.indep_stmts.append(stmt)
				else:
					# Skipping token
					(token, token_upper) = this.getNextTokenNotEOF(tokens)

		object_map = \
			{
			TSQLParser.OBJ_ANONYMOUS_BLOCKS		: this.indep_stmts,
			TSQLParser.OBJ_TABLES					: this.tables,
			TSQLParser.OBJ_VIEWS						: this.views,
			TSQLParser.OBJ_TRIGGERS					: this.triggers,
			TSQLParser.OBJ_PROCEDURES 				: this.procs,
			TSQLParser.OBJ_FUNCTIONS				: this.funcs
			}
			
		return object_map

	#---------------------------------------------------------------------------
	def parseSQLFile(this, sql_filename):
		sql_file = open(sql_filename, "r")
		lines = sql_file.readlines()
		sql_file.close()
		
		this.current_file = sql_filename
		
		# Break the input SQL file up into lexical tokens.
		tokens = TSQLLexer.TSQLLexer(lines)

		# Parse the existing lexical tokens into semantic structures
		try:
			this.object_map = this.parseSQL(tokens)
		except SQLServerObjects.BaseException, e:
			this.die(str(e) + ": at "+tokens.getPosition())
		except SystemExit:
			sys.exit(1)
		except Exception, e:
			sys.stderr.write("At "+tokens.getPosition()+"\n")
			traceback.print_exc()
			sys.exit(1)

		return this.object_map

	#---------------------------------------------------------------------------
	def getObjectMap(this):
		return this.object_map

	#---------------------------------------------------------------------------
	# Should be called after parsing. This is a separate method to facilitate
	# parsing multiple source files as a single logical group of definitions
	def finalize(this):
	
		# We are done parsing files. Set the current_file handle to None so that
		# it is not included in any warnings that are logged by this method.
		this.current_file = None
		
		for item in this.resolution_queue:
			if (isinstance(item, SQLServerObjects.IfStatement)):
				if_block = item
	
				(rs_min, rs_max) = if_block.validateResultSets()
				if (rs_min != rs_max):
					range_str = repr(rs_min) + ".." + str(rs_max)
					this.addWarning(W_PORTABILITY, None, "IF-ELSE introduces variable number of resultsets in "+if_block.getOuterBlock().getProcName()+": range ["+range_str+"]")

			elif (isinstance(item, SQLServerObjects.StoredProc)):
				proc = item
				
				(rs_min,rs_max) = proc.getResultSetRange()
				if (rs_min != rs_max):
					range_str = repr(rs_min) + ".." + repr(rs_max)	# Why the hell does str not work here?
					this.addWarning(W_PORTABILITY, None, "Procedure "+proc.getProcName()+" returns variable number of resultsets (range ["+range_str+"])")

			elif (isinstance(item, SQLServerObjects.ExecProcStatement)):
				exec_stmt = item
				
				#
				# Try to determine if the procedure being called returns any resultsets . If it does
				# then we need to pass appropriate additional reference cursors and modify this
				# procedure appropriately (since it now returns a resultset).
				#
				target_proc = exec_stmt.getTargetProcName();
				if (target_proc is not None):
					rs_count = this.getProcResultSetCount(target_proc)

					if (rs_count is not None):
						# We have resultsets so we need to modify the caller's definition (to
						# include this resultset) and we need to ensure this statement is also
						# aware of the fact that it must pass the appropriate additional 
						# parameter(s)
						if (rs_count > 0):
							exec_stmt.addResultSets(rs_count)
					else:
						this.addWarning(W_PORTABILITY, None, "Can't determine if '"+exec_stmt.getTargetProcName()+"' returns any resultsets, conversion may not be correct")
	