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
import string
import sys
import types
import re
import copy

PLSQL_STATEMENT_TERMINATOR			= ";"
DB2_STATEMENT_TERMINATOR			= "" #"!"
PLSQL_IDENTITY_SEQ_SUFFIX			= "_IDS"
PLSQL_IDENTITY_TRIGGER_SUFFIX		= "_IDT"
TB_TEMPORARY_TABLE_PREFIX 			= "tt_"

PLSQL_CURSOR_TYPE						= "mosaic_types.refcur"
EXEC_REF_CUR_PARAM_PREFIX			= "exec_rs"

EXISTS_ROW_COUNT						= "exists_rowcount_"

EXPRESSION_TYPE_STRING				= "STRING"
EXPRESSION_TYPE_BOOLEAN				= "BOOLEAN"
EXPRESSION_TYPE_NUMERIC				= "NUMERIC"		# Ints, floats etc
EXPRESSION_TYPE_BINARY				= "BINARY"
EXPRESSION_TYPE_DATETIME			= "DATETIME"
EXPRESSION_TYPE_LIST					= "LIST"
EXPRESSION_TYPE_CURSOR				= "CURSOR"
EXPRESSION_TYPE_NULL					= "NULL"
EXPRESSION_TYPE_VOID					= "VOID"
EXPRESSION_TYPE_UNKNOWN				= "UNKNOWN"

DATA_TYPE_VARCHARMAX					= "VARCHARMAX"

DATA_TYPE_EXPRESSION_TYPE_MAP = \
	{
		"SYSNAME"	: EXPRESSION_TYPE_STRING,
		"VARCHAR"	: EXPRESSION_TYPE_STRING,
		"VARCHARMAX": EXPRESSION_TYPE_STRING,
		"NVARCHAR"	: EXPRESSION_TYPE_STRING,
		"CHAR"		: EXPRESSION_TYPE_STRING,
		"NCHAR"		: EXPRESSION_TYPE_STRING,
		"NTEXT"		: EXPRESSION_TYPE_STRING,
		"TEXT"		: EXPRESSION_TYPE_STRING,
		"FLOAT"		: EXPRESSION_TYPE_NUMERIC,
		"BINARY"		: EXPRESSION_TYPE_BINARY,
		"VARBINARY"	: EXPRESSION_TYPE_BINARY,
		"TIMESTAMP"	: EXPRESSION_TYPE_BINARY,
		"IMAGE"		: EXPRESSION_TYPE_BINARY,
		"DATETIME"	: EXPRESSION_TYPE_DATETIME,
		"FLOAT"		: EXPRESSION_TYPE_NUMERIC,
		"BIGINT"		: EXPRESSION_TYPE_NUMERIC,
		"SMALLINT"	: EXPRESSION_TYPE_NUMERIC,
		"TINYINT"	: EXPRESSION_TYPE_NUMERIC,
		"NUMERIC"	: EXPRESSION_TYPE_NUMERIC,
		"DECIMAL"	: EXPRESSION_TYPE_NUMERIC,
		"FLOAT"		: EXPRESSION_TYPE_NUMERIC,
		"INTEGER"	: EXPRESSION_TYPE_NUMERIC,
		"BIT"			: EXPRESSION_TYPE_NUMERIC
	}

EXPRESSION_TYPE_DATA_TYPE_MAP_ORACLE = \
	{
		EXPRESSION_TYPE_BOOLEAN		: "NUMBER",
		EXPRESSION_TYPE_NUMERIC		: "NUMBER",
		EXPRESSION_TYPE_STRING		: "VARCHAR2",
		EXPRESSION_TYPE_VOID			: "VOID",
		EXPRESSION_TYPE_DATETIME	: "TIMESTAMP"
	}

EXPRESSION_TYPE_DATA_TYPE_MAP_DB2 = \
	{
		EXPRESSION_TYPE_BOOLEAN		: "DECIMAL",
		EXPRESSION_TYPE_NUMERIC		: "DECIMAL",
		EXPRESSION_TYPE_STRING		: "VARCHAR",
		EXPRESSION_TYPE_VOID			: "VOID",
		EXPRESSION_TYPE_DATETIME	: "TIMESTAMP"
	}

labelcount = 1
datasource = None
	
###############################################################################

def setDatasource(new_datasource):
	global datasource
	datasource = new_datasource

#---------------------------------------------------------------------------

def getDatasource():
	global datasource
	return datasource

#---------------------------------------------------------------------------

def IsNonPortableImplicitConversion(var_type, expr_type):
	if (var_type == expr_type):
		return 0
	if (expr_type == EXPRESSION_TYPE_NULL):
		return 0	
	if (expr_type == EXPRESSION_TYPE_UNKNOWN):
		return 0	
	return 1

#---------------------------------------------------------------------------

def GetIdentitySequenceName(table_name):
	return table_name + string.lower(PLSQL_IDENTITY_SEQ_SUFFIX)

#---------------------------------------------------------------------------

def GetIdentityTriggerName(table_name):
	return table_name + string.lower(PLSQL_IDENTITY_TRIGGER_SUFFIX)

#---------------------------------------------------------------------------

def BeginObject(oname, ogroup, otype, oid, dependencies=[], target_datasource=None):
	dep_str = string.join(dependencies, ", ")

	if target_datasource is None:
		return "--[BEGIN OBJECT: NAME(%s) GROUP(%s) TYPE(%s) ID(%d)]--[DEPENDENCIES=(%s)]--" % (oname, ogroup, otype, oid, dep_str)
	else:
		return "--[BEGIN OBJECT: NAME(%s) GROUP(%s) TYPE(%s) ID(%d) DATASOURCE(%s)]--[DEPENDENCIES=(%s)]--" % (oname, ogroup, otype, oid, target_datasource, dep_str)

#---------------------------------------------------------------------------

def EndObject(oid):
	return "--[END OBJECT: ID(%d)]--" % (oid)

#---------------------------------------------------------------------------

def BeginExtra(otype, oname, oid):
	return "--[BEGIN EXTRA: %s(%s) ID(%d)]--" % (otype, oname, oid)

#---------------------------------------------------------------------------

def EndExtra(oid):
	return "--[END EXTRA: ID(%d)]--" % (oid)	

#---------------------------------------------------------------------------

def BeginAttribute(otype, oname, oid):
	return "--[BEGIN ATTRIBUTE: %s(%s) ID(%d)]--" % (otype, oname, oid)

#---------------------------------------------------------------------------

def EndAttribute(oid):
	return "--[END ATTRIBUTE: ID(%d)]--" % (oid)	

#---------------------------------------------------------------------------

def BeginPrivilege(otype, ograntee, oid):
	return "--[BEGIN PRIVILEGE: TYPE(%s) GRANTEE(%s) ID(%d)]--" % (otype, ograntee, oid)

#---------------------------------------------------------------------------

def EndPrivilege(oid):
	return "--[END PRIVILEGE: ID(%d)]--" % (oid)


#---------------------------------------------------------------------------

#def GetLastIdentityFunctionName(table_name, col_name):
#	# We don't include the table name at the moment because it's likely to
#	# make the name too long. But that might mean collisions if identity
#	# columns share the same name. Might it be a better idea to make this
#	# something like 'get_last_<sequence_name>'?
#	return "get_last_" + string.lower(col_name)

###############################################################################

class BaseException(Exception):
	#---------------------------------------------------------------------------
	def __init__(this):
		Exception.__init__(this)
		return

###############################################################################

class AbstractMethod(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, object, method):
		BaseException.__init__(this)
		this.object = object
		this.method = method

	#---------------------------------------------------------------------------
	def __str__(this):
		return "Unimplemented abstract method called: "+this.object.__class__.__name__+"."+this.method+"()"

###############################################################################

class InconsistentReturnTypes(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, proc, proc_ret, stmt_ret):
		BaseException.__init__(this)
		this.proc = proc
		this.proc_ret = proc_ret
		this.stmt_ret = stmt_ret

	#---------------------------------------------------------------------------
	def __str__(this):
		return "Inconsistent return types for procedure '"+this.proc.getProcName()+"'\n"+ \
				 "Current return type is "+str(this.proc_ret)+", last RETURN statement evaluates to "+str(this.stmt_ret)+"\n"

###############################################################################

class Unimplemented(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, feature, action):
		BaseException.__init__(this)
		this.feature = feature
		this.action = action

	#---------------------------------------------------------------------------
	def __str__(this):
		return "Unimplemented: " + this.feature + "\n" + \
				 "Recommendation: " + this.action + "\n"

###############################################################################

class InvalidTypeForColumn(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, msg, table_name, col_name, found, expected):
		BaseException.__init__(this)
		this.msg = msg
		this.table_name = table_name
		this.col_name = col_name
		this.found = found
		this.expected = expected
		
		if(this.table_name is None):
			raise "InvalidTypeForColumn constructed with table_name = None"
		if(this.col_name is None):
			raise "InvalidTypeForColumn constructed with col_name = None"
		if(this.found is None):
			raise "InvalidTypeForColumn constructed with found = None"
		if(this.expected is None):
			raise "InvalidTypeForColumn constructed with expected = None"
		
	#---------------------------------------------------------------------------
	def __str__(this):
		return this.msg + ": Column "+this.table_name+"."+this.col_name+" expects type "+this.expected+", found "+str(this.found)

###############################################################################

class InvalidArgType(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, fn_name, found, expected):
		BaseException.__init__(this)
		this.fn_name = fn_name
		this.found = found
		this.expected = expected
		
		if(this.fn_name is None):
			raise "InvalidArgType constructed with fn_name = None"
		if(this.found is None):
			raise "InvalidArgType constructed with found = None"
		if(this.expected is None):
			raise "InvalidArgType constructed with expected = None"
		
	#---------------------------------------------------------------------------
	def __str__(this):
		return "'"+this.fn_name+"' expects type "+this.expected+", found "+str(this.found)
		
###############################################################################

class InvalidType(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, type):
		BaseException.__init__(this)
		this.type = type
		
		if(this.type is None):
			raise "InvalidType constructed with type = None"
		
	#---------------------------------------------------------------------------
	def __str__(this):
		return "'"+this.type+"' is not a known TSQL type"

###############################################################################

class NoOperands(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, object):
		BaseException.__init__(this)
		this.object = object
		
	#---------------------------------------------------------------------------
	def __str__(this):
		return "No operands in getType(): have you overridden getType for class "+str(this.object.__class__.__name__)+"?"

###############################################################################

class InvalidColumn(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, msg):
		BaseException.__init__(this)
		this.msg = msg
		
	#---------------------------------------------------------------------------
	def __str__(this):
		return this.msg
		
###############################################################################

class UnknownColumnInSQLDoc(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, msg):
		BaseException.__init__(this)
		this.msg = msg
		
	#---------------------------------------------------------------------------
	def __str__(this):
		return this.msg

###############################################################################

class InvalidCursorAttrib(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, msg):
		BaseException.__init__(this)
		this.msg = msg
		
	#---------------------------------------------------------------------------
	def __str__(this):
		return this.msg
		
###############################################################################

class InvalidHintType(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, hint_type):
		BaseException.__init__(this)
		this.hint_type = hint_type
		
	#---------------------------------------------------------------------------
	def __str__(this):
		return "Invalid hint type '"+this.hint_type+"'"

###############################################################################

class UnknownVariable(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, variable_name, msg):
		BaseException.__init__(this)
		this.variable_name = variable_name
		this.msg = msg
		
	#---------------------------------------------------------------------------
	def getVariableName(this):
		return '@'+this.variable_name

	#---------------------------------------------------------------------------
	def __str__(this):
		return this.msg

###############################################################################

class UnknownCursor(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, cursor_name, msg):
		BaseException.__init__(this)
		this.cursor_name = cursor_name
		this.msg = msg
		return
		
	#---------------------------------------------------------------------------
	def getCursorName(this):
		return this.cursor_name

	#---------------------------------------------------------------------------
	def __str__(this):
		return this.msg

###############################################################################

class InsufficientInfo(BaseException):
	#---------------------------------------------------------------------------
	def __init__(this, msg):
		BaseException.__init__(this)
		this.msg = msg
		
	#---------------------------------------------------------------------------
	def __str__(this):
		return this.msg

###############################################################################

# Base class for everything that can be rendered as TSQL or PLSQL or DB2
class SQLObject:
	#---------------------------------------------------------------------------
	def __init__(this, sqldoc=None):
		this.current_block = None
		this.sqldoc = sqldoc

	#---------------------------------------------------------------------------
	def setCurrentBlock(this, block):
		this.current_block = block

	#---------------------------------------------------------------------------
	def getCurrentBlock(this):
		return this.current_block

	#---------------------------------------------------------------------------
	def getSQLDoc(this):
		return this.sqldoc

	#---------------------------------------------------------------------------
	# Override and return 1 if you want a blank line after your statement
	def appendLineSeparator(this):
		return 0

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		raise AbstractMethod(this, "toTSQLString")

	#---------------------------------------------------------------------------
	def toTSQLLines(this, tabcount=0):
		return string.split(this.toTSQLString(tabcount), "\n")

	#---------------------------------------------------------------------------
	def toTSQLDropString(this, tabcount=0):
		raise AbstractMethod(this, "toTSQLDropString")

	#---------------------------------------------------------------------------
	def toTSQLDropLines(this):
		return string.split(this.toTSQLDropString(), "\n")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		raise AbstractMethod(this, "toPLSQLString")

	#---------------------------------------------------------------------------
	def toPLSQLLines(this, tabcount=0):
		return string.split(this.toPLSQLString(tabcount), "\n")

	#---------------------------------------------------------------------------
	def toPLSQLDropString(this):
		raise AbstractMethod(this, "toPLSQLDropString")

	#---------------------------------------------------------------------------
	def toPLSQLDropLines(this):
		return string.split(this.toPLSQLDropString(), "\n")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		raise AbstractMethod(this, "toDB2String")

	#---------------------------------------------------------------------------
	def toDB2Lines(this, tabcount=0):
		return string.split(this.toDB2String(tabcount), "\n")

	#---------------------------------------------------------------------------
	def toDB2DropString(this):
		raise AbstractMethod(this, "toDB2DropString")

	#---------------------------------------------------------------------------
	def toDB2DropLines(this):
		return string.split(this.toDB2DropString(), "\n")

	#---------------------------------------------------------------------------
	def toDB2400String(this, tabcount=1):
		return this.toDB2String(tabcount)

	#---------------------------------------------------------------------------
	def toDB2400Lines(this, tabcount=0):
		return string.split(this.toDB2400String(tabcount), "\n")

	#---------------------------------------------------------------------------
	def toDB2400DropString(this):
		raise AbstractMethod(this, "toDB2400DropString")

	#---------------------------------------------------------------------------
	def toDB2400DropLines(this):
		return string.split(this.toDB2400DropString(), "\n")
		
###############################################################################

# Base class for everything that must be rendered with a unique ID for the
# upgrade process
class SQLObjectWithID(SQLObject):
	
	current_global_object_id = 0
	target_upgrade_framework = True
	
	#---------------------------------------------------------------------------
	def __init__(this, sqldoc=None):
		SQLObject.__init__(this, sqldoc)
		this.object_id = None
		this.should_target_dbuf = SQLObjectWithID.target_upgrade_framework
		this.privileges = []
		
		global datasource
		this.target_datasource = datasource

	#---------------------------------------------------------------------------
	# Sets a global module wide flag that each new instance of this
	# class (and subclasses) use to initialize their target_upgrade_framework
	# instance member.
	def setGlobalTargetUpgradeFramework(target_uf):
		SQLObjectWithID.target_upgrade_framework = target_uf
	setGlobalTargetUpgradeFramework = staticmethod(setGlobalTargetUpgradeFramework)
	
	#---------------------------------------------------------------------------
	# Updates the target_upgrade_framework instance member. This can be
	# called after object creation to alter the way an object is rendered.
	def setTargetUpgradeFramework(this, target_uf):
		this.should_target_dbuf = target_uf

	#---------------------------------------------------------------------------
	def shouldTargetUpgradeFramework(this):
		return this.target_upgrade_framework

	#---------------------------------------------------------------------------
	def getName(this):
		raise AbstractMethod(this, "getName")
		
	#---------------------------------------------------------------------------
	def getUnqualifiedName(this):
		return this.getName()

	#---------------------------------------------------------------------------
	def initObjectID(new_id):
		SQLObjectWithID.current_global_object_id = new_id
	initObjectID = staticmethod(initObjectID)
	
	#---------------------------------------------------------------------------
	def getNextObjectID(this):
		ret_id = SQLObjectWithID.current_global_object_id
		SQLObjectWithID.current_global_object_id = SQLObjectWithID.current_global_object_id + 1
		return ret_id

	#---------------------------------------------------------------------------
	def getObjectID(this, force_new_id=False):
		if ((this.object_id is None) or (force_new_id)):
			this.object_id = this.getNextObjectID()
			
		return this.object_id
		
	#---------------------------------------------------------------------------
	def escapeSQLString(this, sql):
		return sql.replace("'", "''")

	#---------------------------------------------------------------------------
	def escapeDB2SQLString(this, sql):
		return sql.replace("'", "''")

	#---------------------------------------------------------------------------
	def getDependencies(this):
		return []

	#---------------------------------------------------------------------------
	def getObjectHeader(this, oname, ogroup, otype, force_new_id=False):
		dependencies = this.getDependencies()
		return BeginObject(oname, ogroup, otype, this.getObjectID(force_new_id), dependencies, this.target_datasource)

	#---------------------------------------------------------------------------
	def getObjectTrailer(this):
		return EndObject(this.getObjectID())

	#---------------------------------------------------------------------------
	def getExtraHeader(this, ctype, name):
		return BeginExtra(ctype, name, this.getObjectID())

	#---------------------------------------------------------------------------
	def getExtraTrailer(this):
		return EndExtra(this.getObjectID())

	#---------------------------------------------------------------------------
	def getAttributeHeader(this, ctype, name):
		return BeginAttribute(ctype, name, this.getObjectID())

	#---------------------------------------------------------------------------
	def getAttributeTrailer(this):
		return EndAttribute(this.getObjectID())
		
	#---------------------------------------------------------------------------
	def addPrivilege(this, right, grantee):	
		this.privileges.append(Privilege(right, grantee, this))
		
	#---------------------------------------------------------------------------
	def getPrivileges(this):
		return this.privileges		

	#---------------------------------------------------------------------------
	def getRights(this):
		raise AbstractMethod(this,"getRights")

###############################################################################

# Base class for attributes
class SQLAttributeWithID(SQLObjectWithID):
	
	#---------------------------------------------------------------------------
	def __init__(this, name, parent_object=None):
		SQLObjectWithID.__init__(this)
		this.parent_object = parent_object
		this.name = name

	#---------------------------------------------------------------------------
	def setParent(this, parent_object):
		this.parent_object = parent_object

	#---------------------------------------------------------------------------
	def getName(this):
		return this.name


	#---------------------------------------------------------------------------
	def shouldTargetUpgradeFramework(this):
		return this.parent_object.shouldTargetUpgradeFramework()

	#---------------------------------------------------------------------------
	def renderTSQLCallStatement(this, proc, args):
		return "{call "+proc+"("+string.join(args, ", ")+")}"

	#---------------------------------------------------------------------------
	def renderPLSQLCallStatement(this, proc, args):
		return "{call "+proc+"("+string.join(args, ", ")+")}"

	#---------------------------------------------------------------------------
	def renderDB2SQLCallStatement(this, proc, args):
		return "{call "+proc+"("+string.join(args, ", ")+")}"
		
###############################################################################
class Privilege(SQLObjectWithID):
	
	#---------------------------------------------------------------------------
	def __init__(this, priv_type, grantee, parent_object=None):
		SQLObjectWithID.__init__(this)
		this.priv_type = priv_type
		this.grantee = grantee
		this.parent_object = parent_object

	#---------------------------------------------------------------------------
	def setParent(this, parent_object):
		this.parent_object = parent_object

	#---------------------------------------------------------------------------
	def getType(this):
		return this.priv_type
	
	#---------------------------------------------------------------------------
	def getGrantee(this):
		return this.grantee

	#---------------------------------------------------------------------------
	def shouldTargetUpgradeFramework(this):
		return this.parent_object.shouldTargetUpgradeFramework()
		
	#---------------------------------------------------------------------------
	def getPrivilegeHeader(this, priv_type, grantee):
		return BeginPrivilege(priv_type, grantee, this.getObjectID())		
		
	#---------------------------------------------------------------------------
	def getPrivilegeTrailer(this):
		return EndPrivilege(this.getObjectID())
		
	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		install_stmt = "GRANT "+ this.priv_type + " ON " + this.parent_object.getUnqualifiedName() + " TO " + this.grantee
		rollback_stmt = "REVOKE "+ this.priv_type + " ON " + this.parent_object.getUnqualifiedName() + " FROM " + this.grantee
		
		s = "\n" + this.getPrivilegeHeader(this.priv_type, this.grantee)
		
		s = s + "\n" + install_stmt
		
		s = s + "\n" + this.getPrivilegeTrailer() + "\n"
		
		return s
	
	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		install_stmt = "GRANT "+ this.priv_type + " ON " + this.parent_object.getUnqualifiedName() + " TO " + this.grantee
		rollback_stmt = "REVOKE "+ this.priv_type + " ON " + this.parent_object.getUnqualifiedName() + " FROM " + this.grantee
		
		s = "\n" + this.getPrivilegeHeader(this.priv_type, this.grantee)
		
		s = s + "\n" + install_stmt
		
		s = s + "\n" + this.getPrivilegeTrailer() + "\n"
		
		return s
	
	#---------------------------------------------------------------------------
	def toDB2SQLString(this, tabcount=1):
		object_type = ""
		
		if (isinstance(this.parent_object, StoredProc)):
			object_type = "PROCEDURE" 
		elif (isinstance(this.parent_object, Function)):
			object_type = "FUNCTION"
		else:
			object_type = "TABLE"
		
		install_stmt = "GRANT "+ this.priv_type + " ON " + object_type + " " + this.parent_object.getUnqualifiedName() + " TO " + this.grantee 
		rollback_stmt = "REVOKE "+ this.priv_type + " ON " + object_type + " " + this.parent_object.getUnqualifiedName() + " FROM " + this.grantee 
		
		s = "\n" + this.getPrivilegeHeader(this.priv_type, this.grantee)
		
		s = s + "\n" + install_stmt
		
		s = s + "\n" + this.getPrivilegeTrailer() + "\n"
		
		return s
		
	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return this.toDB2SQLString(tabcount)
		

###############################################################################

class Table(SQLObjectWithID):
	#---------------------------------------------------------------------------
	def __init__(this, name, sqldoc=None):
		SQLObjectWithID.__init__(this, sqldoc)
		this.name = name
		this.columns = []
		this.columns_map = {}

		this.primary_key = None
		this.foreign_keys = []
		this.defaults = []
		this.checks = []
		this.indices = []
		this.uniques = []
	
		this.render_identity_fn = 1
		
		this.custom_tablespace_name = None
	
		if (sqldoc is not None):
			sqldoc.setTable(this)
			
	#---------------------------------------------------------------------------
	def getName(this):
		return this.name

	#---------------------------------------------------------------------------
	def setName(this, name):
		this.name = name

	#---------------------------------------------------------------------------
	def getPLSQLName(this):
		return this.name	

	#---------------------------------------------------------------------------
	def getDB2Name(this):
		return this.name	

	#---------------------------------------------------------------------------
	def getDependencies(this):
		deps = []
		for fk in this.foreign_keys:
			deps.append(fk.getForeignTableName())
		return deps

	#---------------------------------------------------------------------------
	def setPrimaryKeyConstraint(this, pk_name, pk_column_names, clustered):
		for col_name in pk_column_names:
			if not this.columns_map.has_key(string.upper(col_name)):
				raise InvalidColumn("Invalid column '"+col_name+"' for primary key '"+pk_name+"' on table '"+this.getName()+"'")
		
		this.primary_key = PrimaryKey(this, pk_name, pk_column_names, clustered)
		
	#---------------------------------------------------------------------------	
	def getPrimaryKeyConstraint(this):
		return this.primary_key
	
	#---------------------------------------------------------------------------
	def addForeignKeyConstraint(this, fk_name, local_cols, ref_table, ref_cols, on_delete_cascade=False):
		for col_name in local_cols:
			if not this.columns_map.has_key(string.upper(col_name)):
				raise InvalidColumn("Invalid column '"+col_name+"' for foreign key '"+fk_name+"' on table '"+this.getName()+"'")
		
		foreign_key = ForeignKey(this, fk_name, local_cols, ref_table, ref_cols, on_delete_cascade)
		this.foreign_keys.append(foreign_key)

	#---------------------------------------------------------------------------	
	def getForeignKeyConstraints(this):
		return this.foreign_keys

	#---------------------------------------------------------------------------
	def addDefaultConstraint(this, constraint_name, column_name, def_val):
		if not this.columns_map.has_key(string.upper(column_name)):
			raise InvalidColumn("Invalid column '"+column_name+"' for default constraint '"+constraint_name+"' on table '"+this.getName()+"'")

		col = this.columns_map[string.upper(column_name)]
		def_type = def_val.getType()
		if ((col.getDataType().getType() != def_type) and (def_type != EXPRESSION_TYPE_NULL)):
			raise InvalidTypeForColumn("Default constraint '"+str(constraint_name)+"'", this.getName(), column_name, def_type, col.getDataType().getType())

		col.setDefaultVal(def_val)
		default = DefaultConstraint(this, constraint_name, column_name, def_val)
		this.defaults.append(default)
		
	#---------------------------------------------------------------------------	
	def getDefaultConstraints(this):
		return this.defaults
		
	#---------------------------------------------------------------------------
	def addCheckConstraint(this, constraint_name, condition):
		check = CheckConstraint(this, constraint_name, condition)
		this.checks.append(check)

	#---------------------------------------------------------------------------	
	def getCheckConstraints(this):
		return this.checks

	#---------------------------------------------------------------------------
	def addIndex(this, index_name, unique, clustered, index_cols):
		for col_name in index_cols:
			if (not this.columns_map.has_key(string.upper(col_name))):
				raise InvalidColumn("Invalid column '"+col_name+"' for index '"+index_name+"' on table '"+this.getName()+"'")
		
		index = Index(this, index_name, unique, clustered, index_cols)
		this.indices.append(index)

	#---------------------------------------------------------------------------	
	def getIndices(this):
		return this.indices
		
	#---------------------------------------------------------------------------
	def addUniquenessConstraint(this, constraint_name, clustered, unique_cols):
		for col_name in unique_cols:
			if not this.columns_map.has_key(string.upper(col_name)):
				raise InvalidColumn("Invalid column '"+col_name+"' for unique constraint '"+constraint_name+"' on table '"+this.getName()+"'")
		
		unique = UniquenessConstraint(this, constraint_name, clustered, unique_cols)
		this.uniques.append(unique)
		
	#---------------------------------------------------------------------------	
	def getUniqueConstraints(this):
		return this.uniques
			
	#---------------------------------------------------------------------------
	def addColumn(this, column):
		column.setTable(this)
		this.columns.append(column)
		this.columns_map[string.upper(column.getName())] = column

	#---------------------------------------------------------------------------
	def getColumn(this, column_name):
		try:
			return this.columns_map[string.upper(column_name)]
		except KeyError:
			return None

	#---------------------------------------------------------------------------
	def getColumns(this):
		return this.columns
	
	#---------------------------------------------------------------------------	
	def setRenderIdentityFn(this, render):
		this.render_identity_fn = render
		
	#---------------------------------------------------------------------------
	def setDB2CustomTablespaceName(this, tablespace_name):
		this.custom_tablespace_name = tablespace_name
	
	#---------------------------------------------------------------------------	
	def getDB2CustomTablespaceName(this):
		return this.custom_tablespace_name
	
	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		
		s = this.toTSQLCreateTableDDLString()
		
		for column in this.columns:
			s = s + "\n" + column.toTSQLAddColumnString()

		if this.primary_key is not None:
			s = s + "\n" + this.primary_key.toTSQLString() + "\n"
			
		for uc in this.uniques:
			s = s + "\n" + uc.toTSQLString() + "\n"

		for ix in this.indices:
			s = s + "\n" + ix.toTSQLString() + "\n"

		for fk in this.foreign_keys:
			s = s + "\n" + fk.toTSQLString() + "\n"

		for cc in this.checks:
			s = s + "\n" + cc.toTSQLString() + "\n"

		for dc in this.defaults:
			s = s + "\n" + dc.toTSQLString() + "\n"
		
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toTSQLString() + "\n"
		
		s = s + "\n" + this.getObjectTrailer()

		return s
		
		
	#---------------------------------------------------------------------------
	def toTSQLCreateTableDDLString(this):
		s = this.getObjectHeader(this.getName(), "TABLE", "TABLE")
		s = s + "\nCREATE TABLE "+this.getName()+"\n"
		s = s + "(\n"
		num_cols = len(this.columns)
		for column in this.columns:
			s = s + "  " + column.toTSQLString()
			num_cols = num_cols-1
			if num_cols > 0:
				s = s + ","
			s = s + "\n"
		s = s + ")\n"
		return s

		
	#---------------------------------------------------------------------------
	def toTSQLDropString(this,tabcount=0):
		name = this.getName()
		lines = \
			[
			"IF EXISTS(SELECT * FROM sysobjects WHERE NAME = '"+name+"' AND type = 'U')",
			"BEGIN",
			"	DROP TABLE "+name,
			"END",
			"GO",
			""
			]
		return string.join(lines, "\n")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = this.toPLSQLCreateTableDDLString()

		for column in this.columns:
			s = s + "\n" + column.toPLSQLAddColumnString()

		if this.primary_key is not None:
			s = s + "\n" + this.primary_key.toPLSQLString() + "\n"
			
		for uc in this.uniques:
			s = s + "\n" + uc.toPLSQLString() + "\n"

		for ix in this.indices:
			s = s + "\n" + ix.toPLSQLString() + "\n"

		for fk in this.foreign_keys:
			s = s + "\n" + fk.toPLSQLString() + "\n"

		for cc in this.checks:
			s = s + "\n" + cc.toPLSQLString() + "\n"

		for dc in this.defaults:
			s = s + "\n" + dc.toPLSQLString() + "\n"

		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toPLSQLString() + "\n"

		s = s + "\n" + this.getObjectTrailer()

		#
		# Create sequences and triggers for each identity column (should only be one but hey)
		#
		for column in this.columns:
			if (column.isIdentityColumn()):
				#
				# Sequence, trigger and 'get' function for 'identity' column
				#
				s = s + "\n" + column.getPLSQLIdentitySequence()
				s = s + "\n\n" + column.getPLSQLIdentityTrigger()
		
		return s
		
	#---------------------------------------------------------------------------
	def toPLSQLCreateTableDDLString(this):
		s = this.getObjectHeader(this.getName(), "TABLE", "TABLE")
		s = s + "\nCREATE TABLE "+this.getName()+"\n"
		s = s + "(\n"
		num_cols = len(this.columns)
		for column in this.columns:
			s = s + "  " + column.toPLSQLString()
			num_cols = num_cols-1
			if num_cols > 0:
				s = s + ","
			s = s + "\n"
		s = s + ")" +"\n"
		return s

	#---------------------------------------------------------------------------
	def toPLSQLDropString(this):
		name = this.getName();
		lines = \
			[
			"IF (PDF_TABLE_EXISTS("+ name +" = 1) THEN",
			"	EXECUTE IMMEDIATE('DROP TABLE "+name+" CASCADE CONSTRAINTS');",
			"END IF;",
			"/",
			]
		s = string.join(lines, "\n")
		
		for column in this.columns:
			if (column.isIdentityColumn()):
				seq = string.upper(column.getPLSQLIdentitySequenceName())
				trig = string.upper(column.getPLSQLIdentityTrigger())
				
				lines = \
					[
					"IF PDF_SEQUENCE_EXISTS("+seq+") = 1 THEN",
					"	EXECUTE IMMEDIATE('DROP SEQUENCE "+seq+"');",
					"END IF;",
					"/",
					"IF PDF_TRIGGER_EXISTS("+trig+") = 1 THEN",
					"	EXECUTE IMMEDIATE('DROP TRIGGER "++"');",
					"END IF;",
					"/",
					]
				
				s = s + "\n" + string.join(lines, "\n")
		
		return s

	#---------------------------------------------------------------------------
	def toDB2DropString(this):
		name = this.getName()
		lines = \
			["IF PDF_TABLE_EXISTS("+name+") THEN",
			"	DROP TABLE "+name+";",
			"END;"
			]

		return string.join(lines, "\n")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = this.toDB2CreateTableDDLString()

		for column in this.columns:
			s = s + "\n" + column.toDB2AddColumnString()

		if this.primary_key is not None:
			s = s + "\n" + this.primary_key.toDB2String() + "\n"
			
		for uc in this.uniques:
			s = s + "\n" + uc.toDB2String() + "\n"

		for ix in this.indices:
			s = s + "\n" + ix.toDB2String() + "\n"

		for fk in this.foreign_keys:
			s = s + "\n" + fk.toDB2String() + "\n"

		for cc in this.checks:
			s = s + "\n" + cc.toDB2String() + "\n"

		for dc in this.defaults:
			s = s + "\n" + dc.toDB2String() + "\n"

		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toDB2SQLString() + "\n"

		s = s + "\n" + this.getObjectTrailer()

		return s
	
	#---------------------------------------------------------------------------
	def toDB2CreateTableDDLString(this):
		s = this.getObjectHeader(this.getName(), "TABLE", "TABLE")
		s = s + "\nCREATE TABLE "+this.getName()+"\n"
		s = s + "(\n"
		num_cols = len(this.columns)
		for column in this.columns:
			s = s + "  " + column.toDB2String()
			num_cols = num_cols-1
			if num_cols > 0:
				s = s + ","
			s = s + "\n"
		s = s + ")"
		
		if this.custom_tablespace_name is not None:
			s = s + " IN " + this.custom_tablespace_name + " INDEX IN " + this.custom_tablespace_name
		
		s = s + DB2_STATEMENT_TERMINATOR + "\n"
		
		return s
	
	#---------------------------------------------------------------------------
	def toDB2400String(this, tabcount=1):
		s = this.toDB2400CreateTableDDLString()

		for column in this.columns:
			s = s + "\n" + column.toDB2AddColumnString()

		if this.primary_key is not None:
			s = s + "\n" + this.primary_key.toDB2400String() + "\n"
			
		for uc in this.uniques:
			s = s + "\n" + uc.toDB2400String() + "\n"

		for ix in this.indices:
			s = s + "\n" + ix.toDB2400String() + "\n"

		for fk in this.foreign_keys:
			s = s + "\n" + fk.toDB2400String() + "\n"

		for cc in this.checks:
			s = s + "\n" + cc.toDB2400String() + "\n"

		for dc in this.defaults:
			s = s + "\n" + dc.toDB2400String() + "\n"

		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toDB2SQLString() + "\n"

		s = s + "\n" + this.getObjectTrailer()
		return s
		
	#---------------------------------------------------------------------------
	def toDB2400CreateTableDDLString(this):
		s = this.getObjectHeader(this.getName(), "TABLE", "TABLE")
		s = s + "\nCREATE TABLE "+this.getName()+"\n"
		s = s + "(\n"
		num_cols = len(this.columns)
		for column in this.columns:
			s = s + "  " + column.toDB2400String()
			num_cols = num_cols-1
			if num_cols > 0:
				s = s + ","
			s = s + "\n"
		s = s + ")"
		
		if this.custom_tablespace_name is not None:
			s = s + " IN " + this.custom_tablespace_name + " INDEX IN " + this.custom_tablespace_name
		
		s = s + DB2_STATEMENT_TERMINATOR + "\n"
		
		return s

###############################################################################

class TempTable(Table):
	#---------------------------------------------------------------------------
	def __init__(this, name):
		Table.__init__(this,name)
		this.db2_name = None
		this.plsql_name = None

	#---------------------------------------------------------------------------
	def getDB2Name(this):
		 return this.db2_name

	#---------------------------------------------------------------------------
	def getPLSQLName(this):
		return this.plsql_name

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=2):
		s = ""
		s = s + "\n" + TSQLParserTools.TabOut(tabcount,"CREATE TABLE ")+this.getName()+"\n"
		s = s + TSQLParserTools.TabOut(tabcount,"(\n")
		num_cols = len(this.columns)
		for column in this.columns:
			s = s + "  " + TSQLParserTools.TabOut(tabcount,column.toTSQLString())
			num_cols = num_cols-1
			if num_cols > 0:
				s = s + ","
			s = s + "\n"
		s = s + TSQLParserTools.TabOut(tabcount,")\n")
		
		if this.primary_key is not None:
			s = s + "\n" + this.primary_key.toTSQLString() + "\n"
			
		for uc in this.uniques:
			s = s + "\n" + uc.toTSQLString() + "\n"

		for ix in this.indices:
			s = s + "\n" + ix.toTSQLString() + "\n"

		for fk in this.foreign_keys:
			s = s + "\n" + fk.toTSQLString() + "\n"

		for cc in this.checks:
			s = s + "\n" + cc.toTSQLString() + "\n"

		for dc in this.defaults:
			s = s + "\n" + dc.toTSQLString() + "\n"

		return s
		
###############################################################################
# transaction based temporary table
class TransactionBasedTemporaryTable(TempTable):
	#---------------------------------------------------------------------------
	def __init__(this, name):
		TempTable.__init__(this,name)
		this.db2_name = TB_TEMPORARY_TABLE_PREFIX + name[1:]
		this.plsql_name = TB_TEMPORARY_TABLE_PREFIX + name[1:] 
		
	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = this.getObjectHeader(this.getPLSQLName(), "TEMPTABLE", "TEMPTABLE")
		s = s + "\nCREATE GLOBAL TEMPORARY TABLE "+this.getPLSQLName() +"\n"
		s = s + "(\n"
		num_cols = len(this.columns)
		for column in this.columns:
			s = s + "  " + column.toPLSQLString()
			num_cols = num_cols-1
			if num_cols > 0:
				s = s + ","
			s = s + "\n"
		s = s + ")\n"

		s = s + "ON COMMIT DELETE ROWS"

		# we dont render the columns with their tags as for persistent tables

		if this.primary_key is not None:
			s = s + "\n" + this.primary_key.toPLSQLString() + "\n"
			
		for uc in this.uniques:
			s = s + "\n" + uc.toPLSQLString() + "\n"

		for ix in this.indices:
			s = s + "\n" + ix.toPLSQLString() + "\n"

		for fk in this.foreign_keys:
			s = s + "\n" + fk.toPLSQLString() + "\n"

		for cc in this.checks:
			s = s + "\n" + cc.toPLSQLString() + "\n"

		for dc in this.defaults:
			s = s + "\n" + dc.toPLSQLString() + "\n"

		s = s + "\n" + this.getObjectTrailer()

		#
		# Create sequences and triggers for each identity column (should only be one but hey)
		#
		for column in this.columns:
			if (column.isIdentityColumn()):
				#
				# Sequence, trigger and 'get' function for 'identity' column
				#
				s = s + "\n" + column.getPLSQLIdentitySequence()
				s = s + "\n\n" + column.getPLSQLIdentityTrigger()

		return s
	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = ""
		s = s + "\n" + TSQLParserTools.TabOut(tabcount-1,"DECLARE GLOBAL TEMPORARY TABLE SESSION.")
		s = s + this.getDB2Name()+"\n"
		s = s + TSQLParserTools.TabOut(tabcount-1,"(\n")
		num_cols = len(this.columns)
		for column in this.columns:
			s = s + "  " + TSQLParserTools.TabOut(tabcount-1,column.toDB2String())
			num_cols = num_cols-1
			if num_cols > 0:
				s = s + ","
			s = s + "\n"
		s = s + TSQLParserTools.TabOut(tabcount-1,")") + "\n" 
		s = s + TSQLParserTools.TabOut(tabcount-1,"ON COMMIT DELETE ROWS NOT LOGGED WITH REPLACE;") 
		s = s + DB2_STATEMENT_TERMINATOR + "\n"

		if this.primary_key is not None:
			s = s + "\n" + this.primary_key.toDB2String() + "\n"
			
		for uc in this.uniques:
			s = s + "\n" + uc.toDB2String() + "\n"

		for ix in this.indices:
			s = s + "\n" + ix.toDB2String() + "\n"

		for fk in this.foreign_keys:
			s = s + "\n" + fk.toDB2String() + "\n"

		for cc in this.checks:
			s = s + "\n" + cc.toDB2String() + "\n"

		for dc in this.defaults:
			s = s + "\n" + dc.toDB2String() + "\n"

		return s

###############################################################################
# global temporary table in MSSQL parlance
class CreatedTempTable(TempTable):
	#---------------------------------------------------------------------------
	def __init__(this, name):
		TempTable.__init__(this,name)
		this.db2_name = "tt" + name[2:]
		this.plsql_name = "tt" + name[2:]

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = this.getObjectHeader(this.getPLSQLName(), "TABLE", "TABLE")
		s = s + "\nCREATE GLOBAL TEMPORARY TABLE "+this.getPLSQLName() +"\n"
		s = s + "(\n"
		num_cols = len(this.columns)
		for column in this.columns:
			s = s + "  " + column.toPLSQLString()
			num_cols = num_cols-1
			if num_cols > 0:
				s = s + ","
			s = s + "\n"
		s = s + ")\n"

		for column in this.columns:
			s = s + "\n" + column.toPLSQLAddColumnString()

		if this.primary_key is not None:
			s = s + "\n" + this.primary_key.toPLSQLString() + "\n"
			
		for uc in this.uniques:
			s = s + "\n" + uc.toPLSQLString() + "\n"

		for ix in this.indices:
			s = s + "\n" + ix.toPLSQLString() + "\n"

		for fk in this.foreign_keys:
			s = s + "\n" + fk.toPLSQLString() + "\n"

		for cc in this.checks:
			s = s + "\n" + cc.toPLSQLString() + "\n"

		for dc in this.defaults:
			s = s + "\n" + dc.toPLSQLString() + "\n"

		s = s + "\n" + this.getObjectTrailer()

		#
		# Create sequences and triggers for each identity column (should only be one but hey)
		#
		for column in this.columns:
			if (column.isIdentityColumn()):
				#
				# Sequence, trigger and 'get' function for 'identity' column
				#
				s = s + "\n" + column.getPLSQLIdentitySequence()
				s = s + "\n\n" + column.getPLSQLIdentityTrigger()

		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = this.getObjectHeader(this.getDB2Name(), "TABLE", "TABLE")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount-1,"CREATE GLOBAL TEMPORARY TABLE "+this.getDB2Name()) 
		s = s + "\n" + TSQLParserTools.TabOut(tabcount-1,"(\n")
		num_cols = len(this.columns)
		for column in this.columns:
			s = s + "  " + TSQLParserTools.TabOut(tabcount,column.toDB2String())
			num_cols = num_cols-1
			if num_cols > 0:
				s = s + ","
			s = s + "\n"
		s = s + TSQLParserTools.TabOut(tabcount,")") + "\n" 
		s = s + TSQLParserTools.TabOut(tabcount,"ON COMMIT PRESERVE ROWS NOT LOGGED WITH REPLACE;") 
		s = s + DB2_STATEMENT_TERMINATOR + "\n"
		for column in this.columns:
			s = s + "\n" + column.toDB2AddColumnString()

		if this.primary_key is not None:
			s = s + "\n" + this.primary_key.toDB2String() + "\n"
			
		for uc in this.uniques:
			s = s + "\n" + uc.toDB2String() + "\n"

		for ix in this.indices:
			s = s + "\n" + ix.toDB2String() + "\n"

		for fk in this.foreign_keys:
			s = s + "\n" + fk.toDB2String() + "\n"

		for cc in this.checks:
			s = s + "\n" + cc.toDB2String() + "\n"

		for dc in this.defaults:
			s = s + "\n" + dc.toDB2String() + "\n"

		s = s + "\n" + this.getObjectTrailer()
		return s
		
###############################################################################
class PrimaryKey(SQLAttributeWithID):
	#---------------------------------------------------------------------------
	def __init__(this, table, name, column_names, clustered):
		SQLAttributeWithID.__init__(this, name, table)
		this.table = table
		this.column_names = column_names
		this.clustered = (clustered == 1)

	#--------------------------------------------------------------------------
	def getColumnList(this):
		return "("+string.join(this.column_names, ", ")+")"

	#--------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		if (this.clustered == 0):
			cl = " NONCLUSTERED"
		else:
			cl = " CLUSTERED"

		s = "\n" + this.getAttributeHeader("PRIMARY_KEY", this.getName())
		s = s + "\nALTER TABLE "+this.table.getName()+" ADD CONSTRAINT "+this.getName()+" PRIMARY KEY"+cl+"\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.column_names, ",\n\t") + "\n"
		s = s + ")"
		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("PRIMARY_KEY", this.getName())
		s = s + "\nALTER TABLE "+this.table.getPLSQLName() +" ADD CONSTRAINT "+this.getName()+" PRIMARY KEY\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.column_names, ",\n\t") + "\n"
		s = s + ")"
		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def constructDB2String(this, is_clustered):
		s = ""
		if(is_clustered):
			ui_name = "ui" + this.getName()[2:]
			s = s + "\n" + this.getAttributeHeader("INDEX", ui_name)
			s = s + "\nCREATE UNIQUE INDEX "+ui_name+" ON " +this.table.getDB2Name()
			s = s + "(" + string.join(this.column_names,",") + ") CLUSTER"
			s = s + DB2_STATEMENT_TERMINATOR
			s = s + "\n" + this.getAttributeTrailer() + "\n"

		s = s + "\n" + this.getAttributeHeader("PRIMARY_KEY", this.getName())
		s = s + "\nALTER TABLE "+this.table.getDB2Name() +" ADD CONSTRAINT "+this.getName()+" PRIMARY KEY\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.column_names, ",\n\t") + "\n"
		s = s + ")" + DB2_STATEMENT_TERMINATOR 
		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return this.constructDB2String(this.clustered)

	#---------------------------------------------------------------------------
	def toDB2400String(this, tabcount=1):
		# DB2/400 doesn't distinguish between clustered and non-clustered indexes
		return this.constructDB2String(False)

###############################################################################

class ForeignKey(SQLAttributeWithID):
	#---------------------------------------------------------------------------
	def __init__(this, table, name, local_column_names, ref_table, ref_column_names, on_delete_cascade=False):
		SQLAttributeWithID.__init__(this, name, table)
		this.table = table
		this.local_column_names = local_column_names
		this.ref_table = ref_table
		this.ref_column_names = ref_column_names
		this.on_delete_cascade = on_delete_cascade

	#--------------------------------------------------------------------------
	def getLocalColumnList(this):
		return "("+string.join(this.local_column_names, ", ")+")"

	#--------------------------------------------------------------------------
	def getForeignTableName(this):
		return this.ref_table

	#--------------------------------------------------------------------------
	def getForeignColumnList(this):
		return "("+string.join(this.ref_column_names, ", ")+")"

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("FOREIGN_KEY", this.getName())
		
		s = s + "\nALTER TABLE "+this.table.getName()+" ADD CONSTRAINT "+this.getName()+" FOREIGN KEY\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.local_column_names, ",\n\t") + "\n"
		s = s + ")\n"
		s = s + "REFERENCES " + this.ref_table + "\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.ref_column_names, ",\n\t") + "\n"
		s = s + ")"
		if (this.on_delete_cascade):
			s += " ON DELETE CASCADE"
			
		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("FOREIGN_KEY", this.getName())
			
		s = s + "\nALTER TABLE "+this.table.getPLSQLName()+" ADD CONSTRAINT "+this.getName()+" FOREIGN KEY\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.local_column_names, ",\n\t") + "\n"
		s = s + ")\n"
		s = s + "REFERENCES " + this.ref_table + "\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.ref_column_names, ",\n\t") + "\n"
		s = s + ")"
		if (this.on_delete_cascade):
			s += " ON DELETE CASCADE"
				
		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("FOREIGN_KEY", this.getName())
		
		s = s + "\nALTER TABLE "+this.table.getDB2Name() +" ADD CONSTRAINT "+this.getName()+" FOREIGN KEY\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.local_column_names, ",\n\t") + "\n"
		s = s + ")\n"
		s = s + "REFERENCES " + this.ref_table + "\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.ref_column_names, ",\n\t") + "\n"
		s = s + ")"
		if (this.on_delete_cascade):
			s += " ON DELETE CASCADE "+DB2_STATEMENT_TERMINATOR
		else:
			s += DB2_STATEMENT_TERMINATOR
				
		s = s + "\n" + this.getAttributeTrailer()
		return s

###############################################################################

class DefaultConstraint(SQLAttributeWithID):
	#---------------------------------------------------------------------------
	def __init__(this, table, name, column_name, default_value):
		SQLAttributeWithID.__init__(this, name, table)
		this.table = table
		this.column_name = column_name
		this.default_value = default_value
	
	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "-- Default constraint\n"
		s = s + "\n-- has been added to the declaration of table " + this.table.getName()+ "\n"
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = "-- Default constraint\n"
		s = s + "\n-- has been added to the declaration of table " + this.table.getPLSQLName()+ "\n"
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = ""
		if( this.getName() is not None ):
			s = "-- Default constraint " + this.getName() + "\n"
			s = s + "-- has been added to the declaration of table " + this.table.getDB2Name()+ "\n"
		
		return s

###############################################################################

class CheckConstraint(SQLAttributeWithID):
	#---------------------------------------------------------------------------
	def __init__(this, table, name, condition):
		SQLAttributeWithID.__init__(this, name, table)
		this.table = table
		this.condition = condition
	
	#---------------------------------------------------------------------------
	def getExpression(this):
		return this.condition

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("CONSTRAINT", this.getName())
			
		s = s + "\nALTER TABLE "+this.table.getName()+" ADD CONSTRAINT "+this.getName()+" CHECK ("+this.condition.toTSQLString()+")"

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("CONSTRAINT", this.getName())
			
		s = s + "\nALTER TABLE "+this.table.getPLSQLName()+" ADD CONSTRAINT "+this.getName()+" CHECK ("+this.condition.toPLSQLString()+")"

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("CONSTRAINT", this.getName())
			
		s = s + "\nALTER TABLE "+this.table.getDB2Name() +" ADD CONSTRAINT "+this.getName()+" CHECK ("+this.condition.toTSQLString()+")" + DB2_STATEMENT_TERMINATOR

		s = s + "\n" + this.getAttributeTrailer()
		return s

###############################################################################

class UniquenessConstraint(SQLAttributeWithID):
	#---------------------------------------------------------------------------
	def __init__(this, table, name, clustered, column_names):
		SQLAttributeWithID.__init__(this, name, table)
		this.table = table
		this.clustered = clustered
		this.column_names = column_names
	
	#--------------------------------------------------------------------------
	def getColumnList(this):
		return "("+string.join(this.column_names, ", ")+")"

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		if (this.clustered == 0):
			cl = " NONCLUSTERED"
		else:
			cl = " CLUSTERED"

		s = "\n" + this.getAttributeHeader("CONSTRAINT", this.getName())
		
		s = s + "\nALTER TABLE "+this.table.getName()+" ADD CONSTRAINT "+this.getName()+" UNIQUE"+cl+"\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.column_names, ",\n\t") + "\n"
		s = s + ")"

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("CONSTRAINT", this.getName())
		
		s = s + "\nALTER TABLE "+this.table.getPLSQLName() +" ADD CONSTRAINT "+this.getName()+" UNIQUE\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.column_names, ",\n\t") + "\n"
		s = s + ")"

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("CONSTRAINT", this.getName())
		
		s = s + "\nALTER TABLE "+this.table.getDB2Name() +" ADD CONSTRAINT "+this.getName()+" UNIQUE\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.column_names, ",\n\t") + "\n"
		s = s + ")" + DB2_STATEMENT_TERMINATOR

		s = s + "\n" + this.getAttributeTrailer()
		return s

###############################################################################

class Index(SQLAttributeWithID):
	#---------------------------------------------------------------------------
	def __init__(this, table, name, unique, clustered, column_names):
		SQLAttributeWithID.__init__(this, name, table)
		this.table = table
		this.unique = unique
		this.clustered = clustered
		this.column_names = column_names

	#--------------------------------------------------------------------------
	def getColumnList(this):
		return "("+string.join(this.column_names, ", ")+")"

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		uq = ""
		if this.unique != 0:
			uq = " UNIQUE"
		
		cl = ""
		if this.clustered != 0:
			cl = " CLUSTERED"
		else:
			cl = " NONCLUSTERED"

		s = "\n" + this.getAttributeHeader("INDEX", this.getName())
		
		s = s + "\nCREATE"+uq+cl+" INDEX "+this.getName()+" ON "+this.table.getName()+"\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.column_names, ",\n\t") + "\n"
		s = s + ")"

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		uq = ""
		if (this.unique != 0):
			uq = " UNIQUE"
		
		s = "\n" + this.getAttributeHeader("INDEX", this.getName())
		
		s = s + "\nCREATE"+uq+" INDEX "+this.getName()+" ON "+this.table.getPLSQLName() +"\n"
		s = s + "("
		
		count = len(this.column_names)
		for col in this.column_names:
			s = s + "\n\t" + col 
			count = count-1
			if (count > 0):
				s = s + ","
		
		s = s + "\n)"

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def constructDB2String(this, clustered_qualifier):
		uq = ""
		if this.unique != 0:
			uq = " UNIQUE"
		
		s = "\n" + this.getAttributeHeader("INDEX", this.getName())
		
		s = s + "\nCREATE"+uq+" INDEX "+this.getName()+" ON "+this.table.getDB2Name() +"\n"
		s = s + "(\n"
		s = s + "\t" + string.join(this.column_names, ",\n\t") + "\n"
		s = s + ")"+ clustered_qualifier + DB2_STATEMENT_TERMINATOR

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		cl = ""
		if this.clustered != 0:
			cl = " CLUSTER"
			
		return this.constructDB2String(cl)

	#---------------------------------------------------------------------------
	def toDB2400String(this, tabcount=1):
		return this.constructDB2String("")

###############################################################################

class Column(SQLAttributeWithID):
	#---------------------------------------------------------------------------
	def __init__(this, name, type, size=None):
		SQLAttributeWithID.__init__(this, name)
		this.table = None
		this.data_type = DataTypeOperand(type, size)
		this.default_val = None
		this.identity = 0
		this.identity_start = None
		this.identity_step = None
		this.nullable = 0

	#---------------------------------------------------------------------------
	def setTable(this, table):
		this.table = table
		this.setParent(table)

	#---------------------------------------------------------------------------
	def setIdentity(this, start=1, step=1):
		this.identity = 1
		this.identity_start = start
		this.identity_step = step

	#---------------------------------------------------------------------------
	def setNullable(this, nullable):
		this.nullable = nullable

	#---------------------------------------------------------------------------
	def setDefaultVal(this, val):
		this.default_val = val

	#---------------------------------------------------------------------------
	def getDefaultVal(this):
		return this.default_val

	#---------------------------------------------------------------------------
	def isNullable(this):
		return(this.nullable == 1)

	#---------------------------------------------------------------------------
	def getDataType(this):
		return this.data_type

	#---------------------------------------------------------------------------
	def isIdentityColumn(this):
		return this.identity != 0

	#---------------------------------------------------------------------------
	def getTSQLIdentityString(this):
		if (this.isIdentityColumn()):
			return "IDENTITY("+str(this.identity_start)+","+str(this.identity_step)+")"
		return ""

	#---------------------------------------------------------------------------
	def getTSQLNullableString(this):
		if (this.isIdentityColumn()):
			return ""
		
		if (this.isNullable()):
			return " NULL"
		
		return " NOT NULL"

	#---------------------------------------------------------------------------
	def getTSQLDefaultString(this):
		if( this.default_val is not None):
			return " DEFAULT " + this.default_val.toTSQLString()
		return ""

	#---------------------------------------------------------------------------
	def getTSQLDefnString(this):
		s = TSQLParserTools.RightPad(this.data_type.toTSQLString(),20,' ')
		s = s + this.getTSQLDefaultString()
		s = s + " "+ this.getTSQLIdentityString()+this.getTSQLNullableString()
		return s

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\t"+TSQLParserTools.RightPad(this.getName(), 20, ' ')+" "+this.getTSQLDefnString()

	#---------------------------------------------------------------------------
	def toTSQLAddColumnString(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("COLUMN", this.getName())
		
		s = s + "\nALTER TABLE "+this.table.getName()+" ADD "+this.getName()+" "+this.getTSQLDefnString()

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def getPLSQLNullableString(this):
		if this.nullable == 0:
			return " NOT NULL"
		return ""
		
	#---------------------------------------------------------------------------
	def getPLSQLDefnString(this):
		s = TSQLParserTools.RightPad(this.data_type.toPLSQLString(), 20, ' ')
		s = s + this.getPLSQLDefaultString()
		s = s + this.getPLSQLNullableString()
		
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\t"+string.strip(TSQLParserTools.RightPad(this.getName(), 30, ' ')+" "+this.getPLSQLDefnString())

	#---------------------------------------------------------------------------
	def toPLSQLAddColumnString(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("COLUMN", this.getName())
			
		s = s + "\nALTER TABLE "+this.table.getPLSQLName() +" ADD "+this.getName()+" "+this.getPLSQLDefnString()

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def getPLSQLIdentitySequenceName(this):
		return GetIdentitySequenceName(this.table.getPLSQLName())

	#---------------------------------------------------------------------------
	def getPLSQLIdentitySequence(this, tabcount=0):
		seq = this.getPLSQLIdentitySequenceName()
		s = "\n" + this.getObjectHeader(seq, "SEQUENCE", "SEQUENCE", force_new_id=True)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "CREATE SEQUENCE ")
		s = s + seq + " START WITH "+str(this.identity_start)+" INCREMENT BY "+str(this.identity_step)
		s = s + " MINVALUE 0"
		s = s + "\n" + this.getObjectTrailer()
		return s

	#---------------------------------------------------------------------------
	def getPLSQLIdentityTrigger(this, tabcount=0):
		seq = this.getPLSQLIdentitySequenceName()
		col = this.getName()
		trigger_name = GetIdentityTriggerName(this.table.getPLSQLName())
		s = "\n" + this.getObjectHeader(trigger_name, "TRIGGER", "TRIGGER", force_new_id=True)
		
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "CREATE OR REPLACE TRIGGER " + trigger_name)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "BEFORE INSERT ON "+this.table.getPLSQLName())
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "FOR EACH ROW")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "BEGIN")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+2, "SELECT "+seq+".NEXTVAL INTO :new."+col+" FROM DUAL;")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "END"+PLSQL_STATEMENT_TERMINATOR)
			
		s = s + "\n" + this.getObjectTrailer()
		
		return s

	#---------------------------------------------------------------------------
	def getPLSQLDefaultString(this):
		if (this.default_val is not None):	
			s =  " DEFAULT " + this.default_val.toPLSQLString()
			return s
		return ""

	#---------------------------------------------------------------------------
	def getDB2NullableString(this):
		if this.nullable == 0:
			return " NOT NULL"
		return ""
	
	#---------------------------------------------------------------------------
	def getDB2IdentityString(this):
		if (this.isIdentityColumn()):
			return " GENERATED BY DEFAULT AS IDENTITY ( START WITH "+str(this.identity_start)+", INCREMENT BY "+str(this.identity_step)+")"
		return ""

	#---------------------------------------------------------------------------
	def getDB2DefaultString(this):
		if (this.default_val is not None):	
			# We render the expression and then replace any brackets around the expression
			# because DB2 doesn't like DEFAULT constraints to include brackets around the 
			# expression
			expr = this.default_val.toDB2String()
			expr = re.sub("^\((.*)\)$", "\g<1>", expr)
			s =  " DEFAULT " + expr
			return s
		return ""

	#---------------------------------------------------------------------------
	def getDB2DefnString(this):
		t = TSQLParserTools.RightPad(this.data_type.toDB2String(), 20, ' ') 
		t = t + this.getDB2IdentityString()  
		t = t + this.getDB2DefaultString() + this.getDB2NullableString() 
		return t

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\t"+TSQLParserTools.RightPad(this.getName(), 20, ' ')+" "+this.getDB2DefnString()

	#---------------------------------------------------------------------------
	def toDB2AddColumnString(this, tabcount=1):
		s = "\n" + this.getAttributeHeader("COLUMN", this.getName())
			
		s = s + "\nALTER TABLE "+this.table.getDB2Name() +" ADD "+this.getName()+" "+this.getDB2DefnString()

		s = s + "\n" + this.getAttributeTrailer()
		return s

	#---------------------------------------------------------------------------
	def getDB2400DefnString(this):
		t = TSQLParserTools.RightPad(this.data_type.toDB2String(), 20, ' ')
		
		# DB2/400 stores VARCHAR columns outside of the table row and references
		# them using a pointer (something like SQL Server's TEXT column). This behaviouR
		# can be overridden using the ALLOCATE keyword, forcing a fixed number of
		# characters to be stored in the row. We force it all in there if it's
		# less than 4000 chars. Anything above that generates a parser warning and
		# should probably be a TEXT column anyway.
		if (this.data_type.getTSQLType() == "VARCHAR"):
			if (this.data_type.getTSQLTypeSize() <= 4000):
				t = t + " ALLOCATE ("+str(this.data_type.getTSQLTypeSize())+")"
		
		t = t + this.getDB2IdentityString()  
		t = t + this.getDB2NullableString() + this.getDB2DefaultString()
		return t

	#---------------------------------------------------------------------------
	def toDB2400String(this, tabcount=1):
		return "\t"+TSQLParserTools.RightPad(this.getName(), 20, ' ')+" "+this.getDB2400DefnString()

###############################################################################

class View(SQLObjectWithID):
	#---------------------------------------------------------------------------
	def __init__(this, name, select_stmt):
		SQLObjectWithID.__init__(this)
		this.name = name
		this.select_stmt = select_stmt
		this.rights = {}

	#---------------------------------------------------------------------------
	def getRights(this):
		return this.rights

	#---------------------------------------------------------------------------
	def getName(this):
		return this.name
	
	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=0):
		s = this.getObjectHeader(this.getName(), "VIEW", "VIEW")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "CREATE VIEW " + this.getName())
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "AS")
		s = s + this.select_stmt.toTSQLString(tabcount+1)
		
		#
		# Allocate the neccessary rights. Views may have rights associated, just 
		# like tables. Normally the rights default to those on the tables, but we
		# will rendered them if they are exlicitly set.
		#
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toTSQLString() + "\n"
			
		s = s + "\n" + this.getObjectTrailer()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=0):
		s = this.getObjectHeader(this.getName(), "VIEW", "VIEW")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "CREATE VIEW " + this.getName())
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "AS")
		s = s + this.select_stmt.toPLSQLString(tabcount+1)[:-1]	# Chop off the extra ;
		
		#
		# Allocate the neccessary rights. Views may have rights associated, just 
		# like tables. Normally the rights default to those on the tables, but we
		# will rendered them if they are exlicitly set.
		#
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toPLSQLString() + "\n"
		
		s = s + "\n" + this.getObjectTrailer()
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=0):
		s = this.getObjectHeader(this.getName(), "VIEW", "VIEW")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "CREATE VIEW " + this.getName())
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "AS")
		s = s + this.select_stmt.toDB2String(tabcount+1)[:-1]
		
		#
		# Allocate the neccessary rights. Views may have rights associated, just 
		# like tables. Normally the rights default to those on the tables, but we
		# will rendered them if they are exlicitly set.
		#
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toDB2SQLString() + "\n"
		
		s = s + "\n" + this.getObjectTrailer()
		return s

###############################################################################

class SQLBlock(SQLObjectWithID):
	#---------------------------------------------------------------------------
	def __init__(this, outer_block, render_begin=1):
		SQLObjectWithID.__init__(this)
		this.statements = []
		this.variables = []
		this.variables_map = {}
		this.cursors = []					# Non-variable cursors
		this.cursors_map = {}
		this.outer_block = outer_block
		this.render_begin = render_begin
		
		this.cur_stmt = None

		this.labelname = None   		#label needed for DB2 LEAVE and CONTINUE statements
		this.hasexecimmediate = False 	#temp variable for exec immediate for DB2
		this.hasexecprepared = False		#temp variable for PREPARE .. EXEC  for DB2LUW
		this.uses_fetch = False				# Set to True if this block references @@FETCH_STATUS
		this.uses_rowcount = False  		# Set to True if this block references @@ROWCOUNT
		this.uses_truncate_table = False		# Set to True if has TRUNCATE TABLE statement	

		this.uses_clob_for_dynamic_sql = False # Set to true if ExecImmediate.expr is 
															# greater than 32K, then we need to use a CLOB	
		this.lvalue_usage = {}
		this.rvalue_usage = {}
		this.usage_map = {}

	#---------------------------------------------------------------------------
	def noteLValueUsage(this, varname):
		varname = string.upper(varname)
		if (this.rvalue_usage.has_key(varname)):
			if (this.lvalue_usage[varname] == 3):
				this.lvalue_usage[varname] = 2
		else:
			this.lvalue_usage[varname] = 1
			this.rvalue_usage[varname] = 3

	#---------------------------------------------------------------------------
	def noteRValueUsage(this, varname):
		varname = string.upper(varname)
		if (this.lvalue_usage.has_key(varname)):
			if (this.rvalue_usage[varname] == 3):
				this.rvalue_usage[varname] = 2
		else:
			this.rvalue_usage[varname] = 1
			this.lvalue_usage[varname] = 3

	#---------------------------------------------------------------------------
	def getStatements(this):
		return this.statements

	#---------------------------------------------------------------------------
	# Compute the two element boolean vector indicating whether or not the 
	# OUTPUT parameter should be rendered is used as an input parameter (index 1)
	# and/or an output parameter (index 2)
	def computeParameterUsageVector(this, varname):
		varname = string.upper(varname)
		
		# We're always an output parameter at the very least
		usage = [False, True]
		
		if (not this.rvalue_usage.has_key(varname)):
			raise "computeParameterUsageVector() called for unknown variable: "+varname

		if (this.rvalue_usage[varname] < this.lvalue_usage[varname]):
			# The variable is evaluated before it is assigned to so the logic assumes
			# it is initialized by the caller. So it must be at least an IN parameter
			usage[0] = True
			if (this.lvalue_usage[varname] == 2):
				# There was an explicit assignment so this needs to be an OUT parameter too
				usage[1] = True

		if (this.lvalue_usage[varname] < this.rvalue_usage[varname]):
			# The variable is assigned to before it is evaluated to so the logic ignores
			# values passed in by the caller. So it must be an OUT parameter
			usage[1] = True
			# Subsequent evaluations are ignored, since it's been set locally
			
		if ((not usage[0]) and (not usage[1])):
			raise "getParameterUsageVector() has an invalid usage Vector"
			
		return usage

	#---------------------------------------------------------------------------
	def getParameterUsageMap(this):
		for key in this.lvalue_usage.keys():
			this.usage_map[key] = this.computeParameterUsageVector(key)

		return this.usage_map

	#---------------------------------------------------------------------------
	# Returns a two element boolean vector indicating whether or not the 
	# OUTPUT parameter should be rendered is used as an input parameter (index 1)
	# and/or an output parameter (index 2)
	#
	# So
	# 		[True, False] == IN
	# 		[False, True] == OUT
	# 		[True, True] == INOUT
	# 		[False, False] == should never happen
	#		None if the parameter was never used
	def getParameterUsage(this, varname):
		try:
			return this.getParameterUsageMap()[string.upper(varname)]
		except KeyError:
			return None

	#---------------------------------------------------------------------------
	def mergeParameterUsageVector(this, varname, usage):
		if (not this.usage_map.has_key(varname)):
			this.usage_map[varname] = usage
			if ((usage[0]) and (usage[1])):
				this.rvalue_usage[varname] = 1
				this.lvalue_usage[varname] = 2
			elif (usage[0]):
				this.lvalue_usage[varname] = 2
				this.rvalue_usage[varname] = 1
			elif (usage[1]):
				this.lvalue_usage[varname] = 1
				this.rvalue_usage[varname] = 2
			else:
				pass

	#---------------------------------------------------------------------------
	def getHasSingleCommitStatement(this):
		return ((len(this.statements) == 1) and (isinstance(this.statements[0], CommitTransactionStatement)))

	#---------------------------------------------------------------------------
	def getCurrentStatement(this):
		return this.cur_stmt

	#---------------------------------------------------------------------------
	def getOuterBlock(this):
		return this.outer_block

	#---------------------------------------------------------------------------
	def getProc(this):
		return this.outer_block.getProc()

	#---------------------------------------------------------------------------
	def getProcName(this):
		return this.outer_block.getProcName()

	#---------------------------------------------------------------------------
	def flagVariableAsLValue(this, var):
		this.outer_block.flagVariableAsLValue(var)

	#---------------------------------------------------------------------------
	def getLastOpenedCursor(this):
		last = None
		for stmt in this.statements:
			if (stmt == this.cur_stmt):
				break
			if (isinstance(stmt, SQLBlock)):
				# Recurse down
				stmt_last = stmt.getLastOpenedCursor()
				if (stmt_last is not None):
					last = stmt_last
			elif (isinstance(stmt, OpenDeclaredCursorStatement)):
				last = stmt.getCursor()
		return last

	#---------------------------------------------------------------------------
	def setUsesFETCH(this):
		this.uses_fetch = True

	#---------------------------------------------------------------------------
	def usesFETCH(this):
		return this.uses_fetch
	
	#---------------------------------------------------------------------------
	def setUsesROWCOUNT(this):
		this.uses_rowcount = True
	
	#---------------------------------------------------------------------------
	def usesROWCOUNT(this):
		return this.uses_rowcount

	#---------------------------------------------------------------------------
	def setHasExecImmediate(this):
		this.hasexecimmediate = True
	
	#---------------------------------------------------------------------------
	def getHasExecImmediate(this):
		return this.hasexecimmediate

	#---------------------------------------------------------------------------
	def setHasExecPrepared(this):
		this.hasexecprepared = True
	
	#---------------------------------------------------------------------------
	def getHasExecPrepared(this):
		return this.hasexecprepared

	#---------------------------------------------------------------------------
	def usesTruncateTable(this):
		return this.uses_truncate_table
	
	#---------------------------------------------------------------------------
	def setUsesTruncateTable(this):
		this.uses_truncate_table = True

	#---------------------------------------------------------------------------
	def usesClobForDynamicSql(this):
		return this.uses_clob_for_dynamic_sql 

	#---------------------------------------------------------------------------
	def setUsesClobForDynamicSql(this):
		this.uses_clob_for_dynamic_sql = True

	#---------------------------------------------------------------------------
	def findOuterWhile(this):
		if( this.outer_block is None ):
			return None
		if( isinstance(this.outer_block, WhileStatement) ):
			return this.outer_block			 
		else:
			return this.outer_block.findOuterWhile()
			
	#---------------------------------------------------------------------------
	# Every entry in the list needs to be compacted until we have a single
	# non-list item. This is the primary resultset for that entry
	def reduceToSingleElement(this, list_entry):
		if (type(list_entry[0]) is not types.ListType):
			return list_entry[0]
		
		return this.reduceToSingleElement(list_entry[0])
	
	#---------------------------------------------------------------------------
	# Every entry in the list needs to be compacted until we have a single
	# non-list item. This is the primary resultset for that entry
	def flattenResultSetTreeForOracle(this, rs, new_rs):
		for entry in rs:
			if (type(entry) is types.ListType):
				new_rs.append(this.reduceToSingleElement(entry))
			else:
				new_rs.append(entry)
			
	#---------------------------------------------------------------------------	
	# Collapse all non-elements into a single list
	def flattenResultSetTreeForDB2(this, rs, new_rs):
		if (type(rs) is types.ListType):
			for item in rs:
				this.flattenResultSetTreeForDB2(item, new_rs)
			return
		new_rs.append(rs)

	#---------------------------------------------------------------------------
	def setLabelName(this):
		if( isinstance(this.current_block, WhileStatement) ):
			outerwhile = this.current_block
		else:
			outerwhile = this.findOuterWhile()

		if ( outerwhile is None ):
			raise InsufficientInfo("There is no outer while loop for BREAK")		

		if( outerwhile.labelname is not None ):
			return outerwhile.labelname
		else:
			global labelcount
			name = "label" + str(labelcount)
			outerwhile.labelname = name	
			labelcount = labelcount + 1
			return name 

	#---------------------------------------------------------------------------
	def substituteStatement(this, old_stmt, new_stmt):
		if (not isinstance(old_stmt, SelectStatement) and not isinstance(new_stmt, UnionStatement)):
			raise 'Unsupported: replacing '+str(old_stmt.__class__)+' with '+str(new_stmt.__class__)
		
		this.newStatementHook(new_stmt)
		new_statements = []
		for stmt in this.statements:
			if (stmt != old_stmt):
				new_statements.append(stmt)
			else:
				new_statements.append(new_stmt)
		this.statements = new_statements

	#---------------------------------------------------------------------------
	def insertStatement(this, statement):
		this.newStatementHook(statement)
		this.statements.insert(0, statement)

	#---------------------------------------------------------------------------
	def addStatement(this, statement):
		this.newStatementHook(statement)
		this.statements.append(statement)
		
		if (isinstance(statement, SQLBlock)):
			stmt_usage_map = statement.getParameterUsageMap()
			for varname in stmt_usage_map.keys():
				this.mergeParameterUsageVector(varname, stmt_usage_map[varname])
	
	#---------------------------------------------------------------------------
	def getLastStatement(this):
		if (len(this.statements) == 0):
			return None
		return this.statements[-1]

	#---------------------------------------------------------------------------
	def newStatementHook(this, statement):
		statement.setCurrentBlock(this)
		
		if (isinstance(statement, IfStatement)):
			for var in statement.getPLSQLExistsVariables():
				this.addGeneratedVariable(var)
		elif (isinstance(statement, DeclaredCursorDeclarationStatement)):
			this.addDeclaredCursor(statement.getCursor())
		elif (isinstance(statement, ReturnStatement)):
			this.getProc().validateReturnType(statement)	
		elif (isinstance(statement, SelectIntoStatement)):
			table_expr = statement.getTableExpression()
			if ((table_expr is not None) and (table_expr.requiresUpdateLock())):
				cursor = this.getProc().addGeneratedDeclaredCursor(statement)
				statement.setImplicitCursor(cursor)
		elif (isinstance(statement, ExecDynamicProcStatement)):
			this.getProc().setHasExecPrepared()
		elif (isinstance(statement, TempTable)):
			this.getProc().recordTempTableCreated(statement)
		elif (isinstance(statement, DropTableStatement)):
			this.getProc().recordTempTableDropped(statement)
		if (isinstance(statement, TruncateTableStatement)):
			this.getProc().setUsesTruncateTable()

	#---------------------------------------------------------------------------
	def addLocalVariable(this, variable):
		if (this.outer_block is not None):
			this.outer_block.addLocalVariable(variable)
		else:
			this.variables.append(variable)
			this.addVariable(variable)

	#---------------------------------------------------------------------------
	def getLocalVariables(this):
		return this.variables

	#---------------------------------------------------------------------------
	def addDeclaredCursor(this, cursor, declared_here=True):
		if (this.outer_block is not None):
			this.outer_block.addDeclaredCursor(cursor, False)

		if (declared_here):
			cursor_name = string.upper(cursor.getName())
			if (not this.cursors_map.has_key(cursor_name)):
				this.cursors.append(cursor)
				this.cursors_map[cursor_name] = cursor
			else:
				raise Unimplemented(
					"Duplicate cursor names in a proc are not handled",
					" Change the name of the cursor (" + cursor.getName() + ") in proc " + this.getProcName() )   

	#---------------------------------------------------------------------------
	def addCursorVariable(this, cursor):
		return # !!!! DO

	#---------------------------------------------------------------------------
	def addVariable(this, variable):
		this.variables_map[string.upper(variable.getName())] = variable

	#---------------------------------------------------------------------------
	def addGeneratedVariable(this, variable):
		this.outer_block.addGeneratedVariable(variable)

	#---------------------------------------------------------------------------
	def getVariableByName(this, var_name):
		var_name_upper = string.upper(var_name)
		if (not this.variables_map.has_key(var_name_upper)):
			if (this.outer_block is not None):
				return this.outer_block.getVariableByName(var_name)
			else:
				raise UnknownVariable(var_name, "Unknown variable '"+var_name+"' in proc "+this.getProcName())
		return this.variables_map[var_name_upper]
		
	#---------------------------------------------------------------------------
	
	def getDeclaredCursorByName(this, cursor_name):
		cursor_name_upper = string.upper(cursor_name)
		if (not this.cursors_map.has_key(cursor_name_upper)):
			if (this.outer_block is not None):
				return this.outer_block.getDeclaredCursorByName(cursor_name)
			else:
				return Cursor(cursor_name, this)
		return this.cursors_map[cursor_name_upper]

	#---------------------------------------------------------------------------
	def getResultSets(this):
		rs = []
		for stmt in this.statements:
			if (isinstance(stmt, SQLBlock)):
				# Recurse down
				sub_rs = stmt.getResultSets()
				for item in sub_rs:
					rs.append(item)
			elif ((isinstance(stmt, SelectStatement)) and (not isinstance(stmt, SelectIntoStatement))):
				rs.append(stmt)
			elif (isinstance(stmt, ExecProcStatement)):
				param_rs = stmt.getResultSets()
				for item in param_rs:
					rs.append(item)
		return rs

	#---------------------------------------------------------------------------
	def getExecStatements(this):
		exec_stmts = []
		for stmt in this.statements:
			if (isinstance(stmt, SQLBlock)):
				# Recurse down
				sub_exec_stmts = stmt.getExecStatements()
				for item in sub_exec_stmts:
					exec_stmts.append(item)
			elif (isinstance(stmt, ExecProcStatement)):
				exec_stmts.append(stmt)
		return exec_stmts

	#---------------------------------------------------------------------------
	def getResultSetRange(this):
		min_rs_count = 0
		max_rs_count = 0
		for stmt in this.statements:
			if (isinstance(stmt, IfStatement)):
				(if_min,if_max) = stmt.getResultSetRange()
				min_rs_count = min_rs_count + if_min
				max_rs_count = max_rs_count + if_max
			elif (isinstance(stmt, SQLBlock)):
				min_rs_count = min_rs_count + stmt.getResultSetCount()
			elif ((isinstance(stmt, SelectStatement)) and (not isinstance(stmt, SelectIntoStatement))):
				min_rs_count = min_rs_count + 1
				max_rs_count = max_rs_count + 1
			elif (isinstance(stmt, ExecProcStatement)):
				min_rs_count = min_rs_count + stmt.getResultSetCount()
				max_rs_count = max_rs_count + stmt.getResultSetCount()

		return (min_rs_count, max_rs_count)

	#---------------------------------------------------------------------------
	def getResultSetCount(this):
		return len(this.getResultSets())

	#---------------------------------------------------------------------------
	def getTSQLLocalVariableString(this, tabcount):
		s = ""
		for var in this.variables:
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "DECLARE " + var.toTSQLString())
		return s

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "BEGIN")
		s = s + this.getTSQLLocalVariableString(tabcount+1)
		for this.cur_stmt in this.statements:
			s = s + this.cur_stmt.toTSQLString(tabcount+1)
			if ((this.cur_stmt.appendLineSeparator()) and (this.cur_stmt != this.statements[-1])):
				s = s + "\n"
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "END")
		return s

	#---------------------------------------------------------------------------
	def returnsConsistently(this):
		rt = this.getReturnType()
		if ((rt is None) or (rt == EXPRESSION_TYPE_VOID)):
			return True

		# Check we have a top-level RETURN statement since we know there's at least
		# one path involving a RETURN statement and that the return types match.
		# Note: We check for top-level IF ladders that include an unconditional ELSE block
		# and through which there is no path that doesn't return. These are essentially
		# equivalent to a plain old RETURN statement since control can never pass
		# beyond them.
		top_level_rt = None
		for stmt in this.statements:
			if (isinstance(stmt, ReturnStatement)):
				top_level_rt = stmt.getReturnType()
				break
			elif (isinstance(stmt, IfStatement)):
				test_rt = stmt.getReturnType()
				if (test_rt is not None):
					top_level_rt = test_rt
					break
		return rt == top_level_rt
		
	#---------------------------------------------------------------------------
	def getReturnType(this):
		for stmt in this.statements:
			if (isinstance(stmt, SQLBlock)):
				# Recurse down
				rt = stmt.getReturnType()
				if (rt is not None):
					return rt
			elif (isinstance(stmt, ReturnStatement)):
				rt = stmt.getReturnType()
				if (rt is not None):
					return rt
				else:
					return None
		return None

	#---------------------------------------------------------------------------
	def getPLSQLReturnType(this):
		rt = this.getReturnType()
		if (rt is None):
			return rt
		return EXPRESSION_TYPE_DATA_TYPE_MAP_ORACLE[rt]

	#---------------------------------------------------------------------------
	def getDB2ReturnType(this):
		rt = this.getReturnType()
		if (rt is None):
			return rt
		return EXPRESSION_TYPE_DATA_TYPE_MAP_DB2[rt]

	#---------------------------------------------------------------------------
	def getPLSQLBlockBeginString(this, tabcount):
		s = ""
		if (this.render_begin != 0):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "BEGIN")
		return s

	#---------------------------------------------------------------------------
	def getPLSQLBlockEndString(this, tabcount):
		return "\n" + TSQLParserTools.TabOut(tabcount, "END;")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = ""
		s = s + this.getPLSQLBlockBeginString(tabcount)
		for this.cur_stmt in this.statements:
		 	if( not isinstance(this.cur_stmt,TempTable) ):
				s = s + this.cur_stmt.toPLSQLString(tabcount+1)
				if ((this.cur_stmt.appendLineSeparator()) and (this.cur_stmt != this.statements[-1])):
					s = s + "\n"
		s = s + this.getPLSQLBlockEndString(tabcount)
		return s

	#---------------------------------------------------------------------------
	def getDB2BlockBeginString(this, tabcount):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "BEGIN")
		return s

	#---------------------------------------------------------------------------
	def getDB2BlockBeginAtomicString(this, tabcount):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "BEGIN ATOMIC")
		return s

	#---------------------------------------------------------------------------
	def getDB2BlockEndString(this, tabcount):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "END" + DB2_STATEMENT_TERMINATOR)
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = TSQLParserTools.TabOut(tabcount, "")

		for this.cur_stmt in this.statements:
			if (isinstance(this.cur_stmt,TempTable)):
				pass		
			elif (isinstance(this.cur_stmt, SelectStatement) and not isinstance(this.cur_stmt, SelectIntoStatement)):
				#
				# Standalone select statement. Under DB2 we render this as an OPEN <cursor>
				# which has already been declared as a local.
				#
				s = s + "\n" + this.cur_stmt.toDB2OpenCursorString(tabcount+1)

				proc = this.getProc()
				if (proc.usesROWCOUNT()):
					# SELECT statements always generate a row count
					s = s + "\n" + TSQLParserTools.TabOut(tabcount+1,"GET DIAGNOSTICS vg_row_count = ROW_COUNT;")
			else:
				s = s + this.cur_stmt.toDB2String(tabcount+1)
				
				#
				# For multi row statements followed by a reference to @@ROWCOUNT we need to pull out
				# the ROW_COUNT diagnostic value. 
				#
				if (isinstance(this.cur_stmt, MultiRowStatement)):
					proc = this.getProc()
					if (proc.usesROWCOUNT() and this.cur_stmt.generatesRowCount()):
							s = s + "\n" + TSQLParserTools.TabOut(tabcount+1,"GET DIAGNOSTICS vg_row_count = ROW_COUNT;")

			if ((this.cur_stmt.appendLineSeparator()) and (this.cur_stmt != this.statements[-1])):
				s = s + "\n"
		
		return s

###############################################################################

class Routine(SQLBlock):
	#---------------------------------------------------------------------------
	def __init__(this, name):
		SQLBlock.__init__(this, None)
		this.name = name
		this.parameters = []
		this.parameter_map = {}
		this.rights = {}
		
		this.all_local_variables = []
		this.all_declared_cursors = []
		this.all_declared_cursors_map = {}
	
		this.has_transaction_based_temp_table = None
		this.temp_tables = []
		this.temp_tables_map = {}

		this.xact_abort = False
		this.explicit_trans = False

		# Variables we generated for use in PLSQL transforms
		this.generated_variables = []
		this.generated_cursors = []
		
		# Tracks IN parameters used as lvalues (i.e. that are modified).
		# Any IN parameters that occur in this map must be renamed and
		# assigned to a local variable with the original name (since PL/SQL
		# IN variables are read only).
		this.in_params_as_lvalues = {}
		
		this.exists_var_num = 0

		this.last_returned_type = None

		#stmts that return resultsets (SELECTS)
		this.rs_stmts = []

	#---------------------------------------------------------------------------
	def getRights(this):
		return this.rights

	#---------------------------------------------------------------------------
	def getProc(this):
		return this

	#---------------------------------------------------------------------------
	def getProcName(this):
		return this.name

	#---------------------------------------------------------------------------
	def getHasTransactionBasedTempTable(this):
		return this.has_transaction_based_temp_table

	#---------------------------------------------------------------------------
	def setHasTransactionBasedTempTable(this, value):
		this.has_transaction_based_temp_table = value
		
	#---------------------------------------------------------------------------
	def recordTempTableCreated(this, table):
		orig_name = table.getName()
		name = orig_name.upper()
		if (not this.temp_tables_map.has_key(name)):
			this.temp_tables_map[name] = [orig_name,False,False]
			this.temp_tables.append(table)
		this.temp_tables_map[name][1] = [True]

	#---------------------------------------------------------------------------
	def recordTempTableDropped(this, drop_stmt):
		orig_name = drop_stmt.getTableName()
		name = orig_name.upper()
		if (not this.temp_tables_map.has_key(name)):
			this.temp_tables_map[name] = [orig_name,False,False]
		this.temp_tables_map[name][2] = [True]

	#---------------------------------------------------------------------------
	def getTempTables(this):
		orig_names = []
		for table in this.temp_tables:
			orig_names.append(table.getName())
		return orig_names

	#---------------------------------------------------------------------------
	def isTempTableDropped(this, name):
		return this.temp_tables_map[name.upper()][2]

	#---------------------------------------------------------------------------
	def isTempTableCreated(this, name):
		for table in this.temp_tables:
			if (string.upper(table.getName()) == string.upper(name)):
				return True 
		return False

	#---------------------------------------------------------------------------
	def setXactAbort(this, value):
		this.xact_abort = value

	#---------------------------------------------------------------------------
	def isXactAbort(this):
		return this.xact_abort	

	#---------------------------------------------------------------------------
	def setExplicitTrans(this, value):
		this.explicit_trans = value

	#---------------------------------------------------------------------------
	def hasExplicitTrans(this):
		return this.explicit_trans	

	#---------------------------------------------------------------------------
	def getNextExistsVarNum(this):
		this.exists_var_num = this.exists_var_num + 1
		return this.exists_var_num

	#---------------------------------------------------------------------------
	def flagVariableAsLValue(this, variable):
		vname = string.upper(variable.getName())

		if (this.parameter_map.has_key(vname)):
			# It's a parameter, check if its an IN parameter
			param = this.parameter_map[vname]
			param.flagAsLValue()
			if (param.isInputParam()):
				# It's an IN parameter (i.e. readonly in PL/SQL), flag it so we can generate
				# code to copy it to a suitable local for use in the proc
				if (not this.in_params_as_lvalues.has_key(vname)):
					# Only do this the first time we see 'variable'
					this.addGeneratedVariable(param.cloneAsVariable())
					this.in_params_as_lvalues[vname] = variable

	#---------------------------------------------------------------------------
	def addParameter(this, parameter):
		pname = string.upper(parameter.getName())
		this.parameters.append(pname)
		this.parameter_map[pname] = parameter
		this.addVariable(parameter)

	#---------------------------------------------------------------------------
	def getParameters(this):
		return this.parameters

	#---------------------------------------------------------------------------
	# The Routine class must track all locals, even those in sub-blocks
	# so we can render them upfront as locals
	def addLocalVariable(this, variable):
		SQLBlock.addLocalVariable(this, variable)
		this.all_local_variables.append(variable)
		#variable.getDataType().setRenderSize(0)

	#---------------------------------------------------------------------------
	# The Routine class must track all declared cursors, even those in sub-blocks
	# so we can render them upfront as locals
	def addDeclaredCursor(this, cursor, declared_here=True):
		if (declared_here):
			SQLBlock.addDeclaredCursor(this, cursor)
		
		cursor_name = string.upper(cursor.getName())
		if (not this.all_declared_cursors_map.has_key(cursor_name)):
			this.all_declared_cursors.append(cursor)
			this.all_declared_cursors_map[cursor_name] = cursor

	#---------------------------------------------------------------------------
	def getDeclaredCursorByName(this, cursor_name):
		cursor_name_upper = string.upper(cursor_name)
		if (this.all_declared_cursors_map.has_key(cursor_name_upper)):
			return this.all_declared_cursors_map[cursor_name_upper]

		return SQLBlock.getDeclaredCursorByName(this, cursor_name)
		
	#---------------------------------------------------------------------------
	def addGeneratedDeclaredCursor(this, select_stmt):
		cursor_name = "c_gen_"+str(len(this.generated_cursors)+1)
		cursor = Cursor(cursor_name, this)
		cursor.flagAsLocalCursor()
		cursor.setSelectStatement(select_stmt)
		this.generated_cursors.append(cursor)
		return cursor
	
	#---------------------------------------------------------------------------
	def addGeneratedVariable(this, variable):
		this.generated_variables.append(variable)
		#variable.getDataType().setRenderSize(0)

	#---------------------------------------------------------------------------
	def getReturnType(this):
		return this.last_returned_type

	#---------------------------------------------------------------------------
	def getResultSetCount(this):
		return len(this.getResultSets())

	#---------------------------------------------------------------------------
	# Called as RETURN statements are added to a routine to check they're consistent
	# with the most recently added RETURN.
	def validateReturnType(this, statement):
		if (this.last_returned_type is None):
			this.last_returned_type = statement.getReturnType()
		else:
			stmt_rt = statement.getReturnType()
			if (stmt_rt != this.last_returned_type):
				raise InconsistentReturnTypes(this.getProc(), this.last_returned_type, stmt_rt)
		
	#---------------------------------------------------------------------------
	def getTSQLParamString(this):
		s = ""
		count = len(this.parameters)
		if (count > 0):
			s = s + "\n"
		for pname in this.parameters:
			param = this.parameter_map[pname]
			s = s + "\t" + param.toTSQLParameter(this)
			count = count - 1
			if (count > 0):
				s = s + ",\n"
		return s

	#---------------------------------------------------------------------------
	def toTSQLString(this,tabcount=0):
		raise AbstractMethod(this,"toTSQLString")

	#---------------------------------------------------------------------------
	def toTSQLDropString(this,tabcount=0):
		raise AbstractMethod(this,"toTSQLDropString")
	
	#---------------------------------------------------------------------------
	def assignPLSQLResultSetNumber(this, list_entry, rs_num):
		if (type(list_entry) is types.ListType):
			for entry in list_entry:
				this.assignPLSQLResultSetNumber(entry, rs_num)
		else:
			list_entry.setPLSQLResultSetNumber(rs_num)

	#---------------------------------------------------------------------------
	def assignPLSQLResultSetNumbers(this, rs_tree, rs_count):
		rs_num = 1
		for item in rs_tree:
			this.assignPLSQLResultSetNumber(item, rs_num)
			rs_num = rs_num + 1

	#---------------------------------------------------------------------------
	def getPLSQLParamString(this):
		#
		# Check for any SELECT statements that are not SELECT INTO statements
		# (i.e. that open a resultset to return to the caller). For each one
		# we need an output cursor. We might need to assume either only one
		# RS per proc, or that every SELECT stmt is a new resultset. The former
		# seems more likely.
		#
		rs_tree = this.getResultSets()
		
		# We need to take a 'vertical slice' out of the resultset structure.
		# It's a list of nested lists representing all the resultsets within
		# the proc, including those within if-else ladders. We want only the
		# resultsets from the primary if of such ladders and we want to flatten
		# the resulting subset so that the nesting disappears.
		rs = []
		this.flattenResultSetTreeForOracle(rs_tree, rs)
		
		# Now we know exactly how many resultsets we need to return. We'll walk
		# the original tree handing out resultset numbers.
		this.assignPLSQLResultSetNumbers(rs_tree, len(rs))
		
		ref_cursor_params = []
		for stmt in rs:
			ref_cursor_params.append(stmt.getPLSQLCursorName())
		
		s = ""
		count = len(this.parameters) + len(ref_cursor_params)
		if (count > 0):
			s = s + "\n"
			(prefix,suffix) = ("(",")")
		else:
			(prefix,suffix) = ("","")

		for pname in this.parameters:
			param = this.parameter_map[pname]
			s = s + "\t" + param.toPLSQLParameter(this)
			count = count - 1
			if (count > 0):
				s = s + ",\n"

		cursor_type_defn = TSQLParserTools.RightPad(" IN OUT", 8, ' ') + " "+PLSQL_CURSOR_TYPE

		# Ref cursor parameters if required
		for refcur in ref_cursor_params:
			s = s + "\t" + TSQLParserTools.RightPad(refcur, 30, ' ') + " " + cursor_type_defn
			count = count - 1
			if (count > 0):
				s = s + ",\n"

		return prefix + s + suffix

	#---------------------------------------------------------------------------
	def getPLSQLLocalVariableString(this, tabcount):
		s = ""
		
		# Original locals
		for var in this.all_local_variables:
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, var.toPLSQLString()+";")
			
		# Declared cursor variables
		for cursor in this.all_declared_cursors:
			if (cursor.isLocalCursor() == 1):
				cs = "CURSOR "+cursor.getName()+" IS" #TSQLParserTools.RightPad(cursor.getName(), 30, ' ')+" "+PLSQL_CURSOR_TYPE+";"
				cs = cs + cursor.getPLSQLSelectStatement(tabcount+1)
			else:
				cs = TSQLParserTools.RightPad(cursor.getName(), 30, ' ')+" "+PLSQL_CURSOR_TYPE+";"
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, cs)

		# Generated cursors
		for cursor in this.generated_cursors:
			cs = TSQLParserTools.RightPad(cursor.getName(), 30, ' ')+" "+PLSQL_CURSOR_TYPE+";"
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, cs)

		# Generated cursor state variables
		for cursor in this.generated_cursors:
			state_var = TSQLParserTools.RightPad(cursor.getName()+"_s", 30, ' ')+" NUMBER(10,0);"
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, state_var)

		# Generated variables
		for var in this.generated_variables:
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, var.toPLSQLString()+";")

		if (this.usesFETCH()):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, TSQLParserTools.RightPad("vg_fetch_status", 30, ' ')+" NUMBER(10,0);")

		return s

	#---------------------------------------------------------------------------
	def getPLSQLBlockBeginString(this, tabcount):
		s = SQLBlock.getPLSQLBlockBeginString(this, tabcount)

		# Generated cursor state variables
		for cursor in this.generated_cursors:
			state_var = cursor.getName()+"_s"
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, state_var+" := 0;")

		if (len(this.in_params_as_lvalues) == 0):
			return s
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "-- Copy read-only parameters to writeable locals")
		for pname in this.in_params_as_lvalues.keys():
			param = this.in_params_as_lvalues[pname]
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, param.toPLSQLVariable()+" := "+param.toPLSQLParamVariable()+";")
		s = s + "\n"
		return s

	#---------------------------------------------------------------------------
	def getPLSQLBlockEndString(this, tabcount):
		s = ""
		for cursor in this.generated_cursors:
			# We might actually need to wrap the whole routine in an exception
			# handler to ensure cursors are closed. Docs suggest Oracle is not
			# good about doing this automatically.
			state_var = cursor.getName()+"_s"
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "IF ("+state_var+" = 1) THEN")
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "	CLOSE "+cursor.getName()+";")
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "END IF;")

		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "END"+PLSQL_STATEMENT_TERMINATOR)
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=0):
		raise AbstractMethod(this,"toPLSQLString")		

	#---------------------------------------------------------------------------
	def toPLSQLDropString(this):
		raise AbstractMethod(this,"toPLSQLString")		
	
	#---------------------------------------------------------------------------
	def getDB2ParamString(this):
		s = ""
		count = len(this.parameters)
		if (count > 0):
			s = s + "\n"
		for pname in this.parameters:
			param = this.parameter_map[pname]
			s = s + "\t" + param.toDB2Parameter(this)
			count = count - 1
			if (count > 0):
				s = s + ",\n"
		return s

	#---------------------------------------------------------------------------
	def getDB2SetDefaultParameterVariableValues(this, tabcount=1):
		s = ""
		for pname in this.parameters:
			param = this.parameter_map[pname]
			if( param.default is not None): 
				if (param.default.getType() != "NULL" ):
					s = s + "\n" + TSQLParserTools.TabOut(tabcount,"IF( ")
					s = s + param.toDB2Variable() + " IS NULL ) THEN"
					s = s + "\n" + TSQLParserTools.TabOut(tabcount+1," SET ") 
					s = s + param.toDB2Variable() + param.getDB2DefaultValueString() + ";"
					s = s + "\n" + TSQLParserTools.TabOut(tabcount,"END IF;\n")  
		return s

	#---------------------------------------------------------------------------
	def getDB2400LocalVariableString(this, tabcount):
		s = ""
		s = s + this.getDB2SQLCODEVariable(tabcount)
		s = s + this.getDB2GenericLocalVariableString(tabcount)	
		return s
	
	#---------------------------------------------------------------------------
	def getDB2LocalVariableString(this, tabcount):
		s = this.getDB2GenericLocalVariableString(tabcount)	
		if (this.getHasExecPrepared()):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "DECLARE vg_prepared_stmt STATEMENT;")

		return s

	#---------------------------------------------------------------------------
	def getDB2GenericLocalVariableString(this, tabcount):
		s = ""

		# local variables
		for var in this.variables:
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "DECLARE " + var.toDB2String() + ";")
	
  		# Generated variables
		for var in this.generated_variables:
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "DECLARE " +var.toDB2String()+";")

		# Generated cursor state variables
		for cursor in this.generated_cursors:
			state_var = cursor.getName()+"_s"
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "DECLARE " +state_var+" INTEGER;")

		if (this.usesFETCH()):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "DECLARE ")
			s = s + TSQLParserTools.RightPad("vg_fetch_status",30,' ') + " INT;"
		if (this.usesROWCOUNT()):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "DECLARE ")
			s = s + TSQLParserTools.RightPad("vg_row_count",30,' ') + " INT;"
		if (this.getHasExecImmediate() or this.getHasExecPrepared()):
			# DB2/LUW supports 32672 and DB2/400 32740, so we use the smallest.
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "DECLARE ")

			# if the dynamic sql statement is greater than 32672 then use a CLOB
			if (this.usesClobForDynamicSql()):
				s = s + TSQLParserTools.RightPad("vg_exec_immediate",30,' ') + " CLOB;"
			else:
				s = s + TSQLParserTools.RightPad("vg_exec_immediate",30,' ') + " VARCHAR(32672);"
	
		return s
	
	#---------------------------------------------------------------------------
	def getDB2PlatformCursorDeclarations(this, tabcount):
		return_modifier = " TO CLIENT"

		s = ""
		for cursor in this.all_declared_cursors:
			s = s + "\n" + cursor.toDB2DeclarationString(tabcount)
		
		# Generated cursors
		for cursor in this.generated_cursors:
			s = s + "\n" + cursor.toDB2DeclarationString(tabcount)

		# generate cursor names for statements that return resultsets (i.e select statement)
		rs_tree = this.getResultSets()
	
		this.rs_stmts = []
		this.flattenResultSetTreeForDB2(rs_tree, this.rs_stmts)

		rs_num = 1	
		for stmt in this.rs_stmts:
			t = stmt.toDB2DeclarationString(tabcount+1)
			if( t == "" ):
				pass
			else:
				stmt.setDB2Cursor(rs_num)
				s = s + "\n" + stmt.toDB2CursorDeclarationString(tabcount)
			rs_num = rs_num + 1  

		return s
		
	#---------------------------------------------------------------------------
	def getDB2400PlatformCursorDeclarations(this, tabcount):
		return_modifier = ""
		
		s = ""
		for cursor in this.all_declared_cursors:
			s = s + "\n" + cursor.toDB2400DeclarationString(tabcount) 

		# Generated cursors
		for cursor in this.generated_cursors:
			s = s + "\n" + cursor.toDB2400DeclarationString(tabcount)

		# generate cursor names for statements that return resultsets (i.e select statement)
		rs_tree = this.getResultSets()
		
		rs = []
		this.flattenResultSetTreeForDB2(rs_tree, rs)

		rs_num = 1
		for stmt in rs:
			t = stmt.toDB2DeclarationString(tabcount+1)
			if( t == "" ):
				pass
			else:
				stmt.setDB2Cursor(rs_num)
				s = s + "\n" + stmt.toDB2CursorDeclarationString(tabcount)
				rs_num = rs_num + 1  

		return s

	#---------------------------------------------------------------------------
	def getDB2CursorDeclarations(this, tabcount):
		return this.getDB2PlatformCursorDeclarations(tabcount)

	#---------------------------------------------------------------------------
	def getDB2400CursorDeclarations(this, tabcount):
		return this.getDB2400PlatformCursorDeclarations(tabcount)

	#--------------------------------------------------------------------------
	def getDB2WritableLocalsAssignment(this, tabcount=1):
		s = ""
		if (len(this.in_params_as_lvalues) == 0):
			return s
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "-- Copy read-only parameters to writeable locals")
		for pname in this.in_params_as_lvalues.keys():
			param = this.in_params_as_lvalues[pname]
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "SET " + param.toDB2Variable()+" = "+param.getDB2ParamVariableName()+";")
		return s
	
	#--------------------------------------------------------------------------
	def getDB2TransactionBasedTemporaryTableDeclaration(this,tabcount=1):
		s = ""	
		for table in this.temp_tables:
			this.setHasTransactionBasedTempTable("true")
			s = s + table.toDB2String(tabcount+1)
		return s	

	#--------------------------------------------------------------------------
	def getDB2SQLCODEVariable(this, tabcount=1):
		s = ""
		if (this.usesFETCH()):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "DECLARE ")
			s = s + TSQLParserTools.RightPad("SQLCODE",30,' ') + " INT DEFAULT 0;"	
		return s

	#--------------------------------------------------------------------------
	def getDB2VariableDeclaration(this, tabcount=1):
		s = TSQLParserTools.TabOut(tabcount, "")
		s = s + this.getDB2SQLCODEVariable(tabcount+1) 
		s = s + this.getDB2TransactionBasedTemporaryTableDeclaration(tabcount+1)		

		# Add BEGIN block if we have transaction based temp table. 
		# This is to ensure that cursors that refer to the DGTT are declared
		# after the DGTT is declared. 
		if (this.getHasTransactionBasedTempTable() == "true"):
			#tabbing needs to be adjusted for the second compound block
			tabcount = tabcount+1
			s = s + this.getDB2BlockBeginString(tabcount)

		s = s + this.getDB2LocalVariableString(tabcount+1)
		s = s + this.getDB2CursorDeclarations(tabcount+1)
		
		return s

	#--------------------------------------------------------------------------
	def getDB2SetVariables(this, tabcount=1):
		s = ""	
		# assign readonly parameters to writeable locals
		s = s + this.getDB2WritableLocalsAssignment(tabcount+1)
		
		# DB2 does not support default values for parameter variables, so we must set them here 
		s = s + "\n" + this.getDB2SetDefaultParameterVariableValues(tabcount+1)

		# Generated cursor state variables
		for cursor in this.generated_cursors:
			state_var = cursor.getName()+"_s"
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "SET "+state_var+" = 0;")

		return s

	#--------------------------------------------------------------------------
	def getDB2400VariableDeclaration(this, tabcount=1):
		s = TSQLParserTools.TabOut(tabcount, "")
		s = s + this.getDB2400LocalVariableString(tabcount+1)
		s = s + this.getDB2400CursorDeclarations(tabcount+1)
		s = s + this.getDB2TransactionBasedTemporaryTableDeclaration(tabcount+1)
		
		# assign readonly parameters to writeable locals
		s = s + this.getDB2WritableLocalsAssignment(tabcount+1)
	
		# DB2 does not support default values for parameter variables, so we must set them here 
		s = s + "\n" + this.getDB2SetDefaultParameterVariableValues(tabcount+1)

		# Generated cursor state variables
		for cursor in this.generated_cursors:
			state_var = cursor.getName()+"_s"
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "SET "+state_var+" = 0;")

		return s

	#---------------------------------------------------------------------------
	def getDB2RollbackExitHandler(this, tabcount):

		s = ""
		if (this.hasExplicitTrans() and this.isXactAbort()):
			s = "\n" + TSQLParserTools.TabOut(tabcount+1,"DECLARE EXIT HANDLER FOR SQLEXCEPTION\n")
			s = s + TSQLParserTools.TabOut(tabcount+1, "BEGIN\n")  
			s = s + TSQLParserTools.TabOut(tabcount+2, "ROLLBACK;\n")  
			s = s + TSQLParserTools.TabOut(tabcount+2, "RESIGNAL;\n")  
			s = s + TSQLParserTools.TabOut(tabcount+1, "END;")  

		return s
	
	#---------------------------------------------------------------------------
	def getDB2BlockEndString(this, tabcount):
		s = ""
		for cursor in this.generated_cursors:
			state_var = cursor.getName()+"_s"
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "IF ("+state_var+" = 1) THEN")
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "	CLOSE "+cursor.getName()+";")
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "END IF;")

		if( this.getHasTransactionBasedTempTable() == "end" ):
			s = "\n" + TSQLParserTools.TabOut(tabcount-1,"END;")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "END" + DB2_STATEMENT_TERMINATOR)

		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=0):
		raise AbstractMethod(this,"toDB2String")		

	#---------------------------------------------------------------------------
	def toDB2DropString(this):
		raise AbstractMethod(this,"toDB2DropString")		
	
###############################################################################
class StoredProc(Routine):
	#---------------------------------------------------------------------------
	def __init__(this, name):
		Routine.__init__(this, name)
		
		this.out_of_scope_temp_tables = {}

	#---------------------------------------------------------------------------
	def getProc(this):
		return this

	#---------------------------------------------------------------------------
	def getProcName(this):
		return this.name

	#---------------------------------------------------------------------------
	# Required for our generic topological sort
	def getName(this):
		return this.name

	#---------------------------------------------------------------------------
	def getDependencies(this):
		deps = {}
		exec_stmts = this.getExecStatements()
		for stmt in exec_stmts:
			target = stmt.getTargetProcName()
			if (target is not None):
				deps[target] = 1
		return deps.keys()

	#---------------------------------------------------------------------------
	def addOutOfScopeTempTable(this, temp_table):
		table_name_upper = string.upper(temp_table.getName())
		if (not this.out_of_scope_temp_tables.has_key(table_name_upper)):
			this.out_of_scope_temp_tables[table_name_upper] = temp_table

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=0):
		s = this.getObjectHeader(this.getProcName(), "PROCEDURE", "PROCEDURE")
		s = s + "\nCREATE PROCEDURE "+this.getProcName()
		s = s + "\n" + this.getTSQLParamString()
		s = s + "\nAS"
		s = s + SQLBlock.toTSQLString(this, tabcount)
		
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toTSQLString() + "\n"

		s = s + "\n" + this.getObjectTrailer()
		
		if (not this.shouldTargetUpgradeFramework()):
			s = s + "\nGO"

		return s

	#---------------------------------------------------------------------------
	def toTSQLDropString(this,tabcount=0):
		name = this.getProcName()
		lines = \
			[
			"IF EXISTS(SELECT * FROM sysobjects WHERE NAME = '"+name+"' AND type = 'P')",
			"BEGIN",
			"	DROP PROCEDURE "+name,
			"END",
			"GO",
			""
			]
		return string.join(lines, "\n")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=0):
		ret_plsql_type = this.getPLSQLReturnType()
		is_function = 0
		type = "PROCEDURE"
		if ((ret_plsql_type is not None) and (ret_plsql_type != EXPRESSION_TYPE_VOID)):
			is_function = 1
			type = "FUNCTION"

		s = this.getObjectHeader(this.getProcName(), "PROCEDURE", "PROCEDURE")
		s = s + "\nCREATE OR REPLACE "+type+" "+this.getProcName()
		s = s + this.getPLSQLParamString()
		
		if (is_function != 0):
			s = s + "\nRETURN\n" + TSQLParserTools.TabOut(tabcount+1, ret_plsql_type)
		
		s = s + "\nIS"
		s = s + this.getPLSQLLocalVariableString(tabcount)
		s = s + SQLBlock.toPLSQLString(this, tabcount)
		
		if (not this.shouldTargetUpgradeFramework()):
			s = s + "\n/\n"
		
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toPLSQLString() + "\n"
		
		s = s + "\n" + this.getObjectTrailer()
		
		for this.cur_stmt in this.statements:
		 	if( isinstance(this.cur_stmt,TempTable) ):
				s = s + "\n\n" + this.cur_stmt.toPLSQLString(tabcount+1)

		return s

	#---------------------------------------------------------------------------
	def toPLSQLDropString(this):
		lines = \
			[
			"DECLARE",
			"	v_rowcount NUMBER;",
			"BEGIN",
			"	SELECT 1 INTO v_rowcount FROM DUAL WHERE",
			"		EXISTS(SELECT * FROM USER_PROCEDURES WHERE PROCEDURE_NAME = '"+this.getProcName()+"');",
			"	EXECUTE IMMEDIATE('DROP PROCEDURE "+this.getProcName()+"');",
			"EXCEPTION",
			"	WHEN NO_DATA_FOUND THEN NULL;",
			"END;",
			"/",
			"RUN",
			""
			]
		return string.join(lines, "\n")
	
	
	#---------------------------------------------------------------------------
	def getDB2ProcOptions(this, tabcount=0):
		s = "LANGUAGE SQL"
		s = s + "\nDYNAMIC RESULT SETS " + str(this.getResultSetCount())		
		s = s + "\nCALLED ON NULL INPUT"
		return s
	
	#--------------------------------------------------------------------------
	def getDB2CreatedTempTableDeclaration(this,tabcount=1):
		s = ""	
		for this.cur_stmt in this.statements:
			if( isinstance(this.cur_stmt,CreatedTempTable) ):
				s = s + this.cur_stmt.toDB2String(tabcount)
		
		return s	

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=0):
		s = this.getObjectHeader(this.getProcName(), "PROCEDURE", "PROCEDURE")
		s = s + "\nCREATE PROCEDURE "+this.getProcName()
		s = s + "(" + this.getDB2ParamString()
		s = s + ")\n"
		s = s + this.getDB2ProcOptions()
		s = s + this.getDB2BlockBeginString(tabcount)
		s = s + Routine.getDB2VariableDeclaration(this, tabcount)
		s = s + Routine.getDB2RollbackExitHandler(this, tabcount)
		s = s + Routine.getDB2SetVariables(this, tabcount)

		if (this.getHasTransactionBasedTempTable() == "true"):
			#tabbing needs to be adjusted for the second compound block
			tabcount = tabcount+1

		s = s + SQLBlock.toDB2String(this, tabcount)

		# Add END block if we have transaction based temp table. 
		# We added a BEGIN to ensure that cursors that refer to the DGTT are declared
		# after the DGTT is declared. 
		if (this.getHasTransactionBasedTempTable() == "true"):
			s = s + this.getDB2BlockEndString(tabcount) + ";"
			#tabbing needs to be adjusted for the second compound block
			tabcount = tabcount-1

		s = s + this.getDB2BlockEndString(tabcount)

		for key in this.out_of_scope_temp_tables:
			if (not this.isTempTableCreated(key)):
				s = s + "\n\n" + this.getExtraHeader("PRE","DGTT")
				s = s + this.out_of_scope_temp_tables[key].toDB2String()[0:-2] + "\n"
				s = s + this.getExtraTrailer() + "\n"
			
		
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toDB2SQLString() + "\n"
	
		s = s + "\n" + this.getObjectTrailer()
		s = s + "\n\n" + this.getDB2CreatedTempTableDeclaration(tabcount)

		return s
		
	#---------------------------------------------------------------------------
	def toDB2DropString(this):
		name = this.getName()
		lines = \
			["IF PDF_PROC_EXISTS(CAST(NULL AS VARCHAR(30)),"+name+") THEN",
			"	DROP PROCEDURE "+name+";",
			"END;"
			]

		return string.join(lines, "\n")

		
	#---------------------------------------------------------------------------
	def toDB2400String(this, tabcount=0):
		s = this.getObjectHeader(this.getProcName(), "PROCEDURE", "PROCEDURE")
		s = s + "\nCREATE PROCEDURE "+this.getProcName()
		s = s + "(" + this.getDB2ParamString()
		s = s + ")\n"
		s = s + this.getDB2ProcOptions()
		s = s + this.getDB2BlockBeginString(tabcount)
		s = s + Routine.getDB2400VariableDeclaration(this, tabcount)
		s = s + SQLBlock.toDB2String(this, tabcount) 
		s = s + this.getDB2BlockEndString(tabcount)
		
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toDB2SQLString() + "\n"
			
		s = s + "\n" + this.getObjectTrailer()
		s = s + "\n\n" + this.getDB2CreatedTempTableDeclaration(tabcount)

		return s

###############################################################################

class AnonymousBlock(Routine):
	
	obj_name_id = 2000000

	#---------------------------------------------------------------------------
	def __init__(this):
		Routine.__init__(this, "anonymous")
	
	#---------------------------------------------------------------------------
	def removeLastStatement(this):
		stmt = this.statements[-1]
		this.statements = this.statements[0:-1]
		return stmt

	#---------------------------------------------------------------------------
	def getStatements(this):
		return this.statements

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=0):
		s = this.getTSQLLocalVariableString(tabcount)
		for stmt in this.statements:
			s = s + "\n\n" + stmt.getObjectHeader("data_" + this.getNextId(), "DATA_INSTALL", "DATA")
			s = s + stmt.toTSQLString(tabcount)
			s = s + "\n" + stmt.getObjectTrailer()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=0):
		locals_count = len(this.getLocalVariables())
		s = ""
		if (locals_count > 0):
			s = TSQLParserTools.TabOut(tabcount, "DECLARE")
			s = s + this.getPLSQLLocalVariableString(tabcount)
			s = s + SQLBlock.toPLSQLString(this, tabcount)
			s = s + "\n/\n"
		else:
			for stmt in this.statements:
				s = s + "\n\n" + stmt.getObjectHeader("data", "DATA_INSTALL", "DATA")
				if (isinstance(stmt, ExecProcStatement)):
					stmt.setRenderStandalone()
				s = s + stmt.toPLSQLString(tabcount)
				s = s + "\n" + stmt.getObjectTrailer()
		
		return s
		
	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=0):
		#s = TSQLParserTools.TabOut(tabcount,"BEGIN ATOMIC\n")
		#s = s + Routine.getDB2VariableDeclaration(this, tabcount)
		s = ""
		for stmt in this.statements:
			s = s + "\n\n" + stmt.getObjectHeader("data", "DATA_INSTALL", "DATA")
			s = s + stmt.toDB2String(tabcount)
			s = s + "\n" + stmt.getObjectTrailer()
		#s = s + "\nEND" + DB2_STATEMENT_TERMINATOR
		return s
		
	#---------------------------------------------------------------------------
	def getNextId(this):
		next_id = str(AnonymousBlock.obj_name_id)
		AnonymousBlock.obj_name_id = AnonymousBlock.obj_name_id + 1
		return next_id

###############################################################################

class Trigger(Routine):
	TYPE_FOR				= "FOR"
	TYPE_AFTER			= "AFTER"
	TYPE_INSTEAD_OF	= "INSTEAD OF"
	
	#---------------------------------------------------------------------------
	def __init__(this, name):
		Routine.__init__(this, None)
		this.name = name
		this.target_object_name = None
		this.trigger_type = None
		this.firing_actions = []
		this.rights = {}

	#---------------------------------------------------------------------------
	def getRights(this):
		return this.rights

	#---------------------------------------------------------------------------
	def getProc(this):
		return this

	#---------------------------------------------------------------------------
	def getProcName(this):
		return this.name

	#---------------------------------------------------------------------------
	def flagVariableAsLValue(this, variable):
		# Triggers don't have parameters so we can ignore
		# this. We have to override it otherwise the parent implementation
		# will eventually run into a non-existent outer block
		pass

	#---------------------------------------------------------------------------
	def setTargetObject(this, object_name):
		this.target_object_name = object_name

	#---------------------------------------------------------------------------
	def setType(this, type):
		this.trigger_type = type

	#---------------------------------------------------------------------------
	def addFiringAction(this, action):
		this.firing_actions.append(action)

	#---------------------------------------------------------------------------
	def getTargetObject(this):
		return this.target_object_name

	#---------------------------------------------------------------------------
	def getCommentString(this):
		s = TSQLParserTools.RightPad("", 80, '-') + "\n" 
		s = s + "-- Trigger "+this.getName() + "\n"
		s = s + TSQLParserTools.RightPad("", 80, '-') + "\n" 
		return s

	#---------------------------------------------------------------------------
	def getParamString(this):
		s = this.getCommentString()
		count = len(this.parameters)
		for param in this.parameters:
			s = s + "\t" + param.toTSQLString()
			count = count - 1
			if (count > 0):
				s = s + ",\n"
		return s

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=0):
		s = "CREATE TRIGGER "+this.getProcName()
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "ON "+this.target_object_name)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "FOR "+string.join(this.firing_actions, ", "))
		s = s + "\nAS"
		s = s + SQLBlock.toTSQLString(this, tabcount)
		
		s = s + "\nGO"
		# No privileges are associated with triggers. Instead the Tables' rights are used.

		return s

	#---------------------------------------------------------------------------
	def getPLSQLLocalVariableString(this, tabcount):
		s = Routine.getPLSQLLocalVariableString(this, tabcount)
		if (s != ""):
			s = "\nDECLARE" + s
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=0):
		raise Unimplemented(
			"Triggers",
			"You'll need to convert these manually I'm afraid.")
		
		#s = "CREATE OR REPLACE TRIGGER "+this.getProcName()
		#s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "AFTER")			# SQL Server Triggers are AFTER triggers
		#s = s + " " + string.join(this.firing_actions, " OR ")
		#s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "ON "+this.target_object_name)
		#s = s + "\n" + TSQLParserTools.TabOut(tabcount, "REFERENCING")
		#s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "OLD AS deleted")
		#s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "NEW AS inserted")
		#s = s + this.getPLSQLLocalVariableString(tabcount)
		#s = s + SQLBlock.toPLSQLString(this, tabcount)
		#s = s + "\n/"
		#return s

	#---------------------------------------------------------------------------
	def toPLSQLDropString(this):
		raise Unimplemented(
			"Triggers",
			"You'll need to convert these manually I'm afraid.")

###############################################################################
class Function(Routine):
	
	#---------------------------------------------------------------------------
	def __init__(this, name):
		Routine.__init__(this, name)
		# strip the dbo prefix for the plsql function name
		tokens = string.split(name, ".")
		if( tokens[0] == "dbo" ): 
			this.pl_name = tokens[-1:][0]
		else:
			this.pl_name = name

		this.return_type = None

	#---------------------------------------------------------------------------
	def getProc(this):
		return this

	#---------------------------------------------------------------------------
	def getProcName(this):
		return this.name

	#---------------------------------------------------------------------------
	# Required for our generic topological sort
	def getName(this):
		return this.name

	#---------------------------------------------------------------------------
	def getDependencies(this):
		# We don't manage function dependencies just yet but we do need this
		# to be able to generalize our build process
		return []

	#---------------------------------------------------------------------------
	def getUnqualifiedName(this):
		return this.pl_name

	#---------------------------------------------------------------------------
	def setReturnType(this,ret_type,ret_size=None):
		this.return_type = DataTypeOperand(ret_type,ret_size)

	#---------------------------------------------------------------------------
	def getType(this):
		return this.return_type.getType()

	#---------------------------------------------------------------------------
	def getReturnType(this):
		return this.return_type.getType()

	#---------------------------------------------------------------------------
	def getCommentString(this):
		s = TSQLParserTools.RightPad("", 80, '-') + "\n" 
		s = s + "-- Function "+this.getName() + "\n"
		s = s + TSQLParserTools.RightPad("", 80, '-') + "\n" 
		return s

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=0):
		s = this.getObjectHeader(this.getUnqualifiedName(), "FUNCTION", "FUNCTION")
		s = s + "\nCREATE FUNCTION "+this.getProcName()
		s = s + "\n" + "(" + this.getTSQLParamString() + ")"
		s = s + "\n" +"RETURNS " + this.return_type.toTSQLString()
		s = s + SQLBlock.toTSQLString(this, tabcount)
		
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toTSQLString() + "\n"

		s = s + "\n" + this.getObjectTrailer()
		
		if (not this.shouldTargetUpgradeFramework()):
			s = s + "\nGO"

		return s

	#---------------------------------------------------------------------------
	def toTSQLDropString(this,tabcount=0):
		name = string.upper(this.getProcName())
		lines = \
			[
			"IF EXISTS(SELECT * FROM sysobjects WHERE NAME = '"+name+"' AND type = 'FN')",
			"BEGIN",
			"	DROP FUNCTION "+name,
			"END",
			"GO",
			""
			]
		return string.join(lines, "\n")

	#---------------------------------------------------------------------------
	def getPLSQLParamString(this):
		#
		# Check for any SELECT statements that are not SELECT INTO statements
		# (i.e. that open a resultset to return to the caller). For each one
		# we need an output cursor. We might need to assume either only one
		# RS per proc, or that every SELECT stmt is a new resultset. The former
		# seems more likely.
		#
		rs = this.getResultSets()
		rs_count = 1
		ref_cursor_params = []
		for stmt in rs:
			if( types(stmt) is types.ListType):
				for stmt2 in stmt:
					rc_name = "resultset"+str(rs_count)
					ref_cursor_params.append(rc_name)
					stmt[0].setPLSQLCursorName(rc_name)
					rs_count = rs_count + 1
			else:
				rc_name = "resultset"+str(rs_count)
				ref_cursor_params.append(rc_name)
				stmt.setPLSQLCursorName(rc_name)
				rs_count = rs_count + 1
		
		s = ""
		count = len(this.parameters) + len(ref_cursor_params)
		if (count > 0):
			s = s + "\n"
			(prefix,suffix) = ("(",")")
		else:
			(prefix,suffix) = ("","")

		for pname in this.parameters:
			param = this.parameter_map[pname]
			s = s + "\t" + param.toPLSQLParameter(this)
			count = count - 1
			if (count > 0):
				s = s + ",\n"

		cursor_type_defn = TSQLParserTools.RightPad(" IN OUT", 8, ' ') + " "+PLSQL_CURSOR_TYPE

		# Ref cursor parameters if required
		for refcur in ref_cursor_params:
			s = s + "\t" + TSQLParserTools.RightPad(refcur, 30, ' ') + " " + cursor_type_defn
			count = count - 1
			if (count > 0):
				s = s + ",\n"

		return prefix + s + suffix

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=0):
		ret_plsql_type = this.getPLSQLReturnType()
		is_function = 0
		type = "PROCEDURE"
		if ((ret_plsql_type is not None) and (ret_plsql_type != EXPRESSION_TYPE_VOID)):
			is_function = 1
			type = "FUNCTION"

		s = this.getObjectHeader(this.getUnqualifiedName(), "FUNCTION", "FUNCTION")
		s = s + "\nCREATE OR REPLACE "+type+" "+this.getUnqualifiedName()
		s = s + this.getPLSQLParamString()
		
		if (is_function != 0):
			s = s + "\nRETURN\n" + TSQLParserTools.TabOut(tabcount+1, ret_plsql_type)
		
		s = s + "\nIS"
		s = s + this.getPLSQLLocalVariableString(tabcount)
		s = s + SQLBlock.toPLSQLString(this, tabcount)
		
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toPLSQLString() + "\n"
			
		s = s + "\n" + this.getObjectTrailer()
		
		return s

	#---------------------------------------------------------------------------
	def toPLSQLDropString(this):
		lines = \
			[
			"DECLARE",
			"	v_rowcount NUMBER;",
			"BEGIN",
			"	SELECT 1 INTO v_rowcount FROM DUAL WHERE",
			"		EXISTS(SELECT * FROM USER_PROCEDURES WHERE PROCEDURE_NAME = '"+string.upper(this.getProcName())+"');",
			"	EXECUTE IMMEDIATE('DROP PROCEDURE "+string.upper(this.getProcName())+"');",
			"EXCEPTION",
			"	WHEN NO_DATA_FOUND THEN NULL;",
			"END;",
			"/",
			"RUN",
			""
			]
		return string.join(lines, "\n")

	#---------------------------------------------------------------------------	
	def getDB2FunctionOptions(this, tabcount=0):
		s = TSQLParserTools.TabOut(tabcount, "\nLANGUAGE SQL")
		s = s + TSQLParserTools.TabOut(tabcount, "\nNO EXTERNAL ACTION")
		s = s + TSQLParserTools.TabOut(tabcount, "\nCALLED ON NULL INPUT")
		return s
		
	#---------------------------------------------------------------------------
	def getDB2ParamString(this):
		s = ""
		count = len(this.parameters)
		if (count > 0):
			s = s + "\n"
		for pname in this.parameters:
			param = this.parameter_map[pname]
			s = s + "\t" + TSQLParserTools.RightPad(param.toDB2Parameter(this), 20, ' ')
			s = s + param.getDB2DefaultValueString()
			count = count - 1
			if (count > 0):
				s = s + ",\n"
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=0):
		s = this.getObjectHeader(this.getUnqualifiedName(), "FUNCTION", "FUNCTION")
		s = s + "\nCREATE FUNCTION "+this.getUnqualifiedName()
		s = s + "\n" + "(" + this.getDB2ParamString() + ")"
		s = s + "\n" +"RETURNS " + this.return_type.toDB2String()
		s = s + this.getDB2FunctionOptions(tabcount)
		sqlblock = SQLBlock.toDB2String(this, tabcount)
		variable_declaration = Routine.getDB2VariableDeclaration(this, tabcount)
		variable_declaration = variable_declaration + Routine.getDB2SetVariables(this, tabcount)

		if (re.match('\s*RETURN', sqlblock) and (variable_declaration == '\n')):
			s = s + sqlblock[:-1]	
		else:	
			s = s + this.getDB2BlockBeginAtomicString(tabcount-1)
			s = s + variable_declaration
			s = s + sqlblock
			s = s + this.getDB2BlockEndString(tabcount)
		
		for privilege in this.getPrivileges():
			s = s + "\n" + privilege.toDB2SQLString() + "\n"
			
		s = s + "\n" + this.getObjectTrailer()

		return s

###############################################################################

# IF statements (and IF-ELSE ladders) are stored as follows:
# An initial IF object (an instance of this class) is created. This is
# the 'initial IF'. ELSE blocks are also instances of this class, and are 
# appended to this initial instance. Instances representing an ELSE block
# will have the 'is_initial_if' member set to false, and may or may not
# have a conditional. The additional else blocks are stored in a list
# as a member of the initial if instance.
class IfStatement(SQLBlock):
	#---------------------------------------------------------------------------
	def __init__(this, outer_block):
		SQLBlock.__init__(this, outer_block)
		this.conditional = None
		this.else_if_blocks = []
		this.is_initial_if = 1
		this.exists_var_num = -1

	#---------------------------------------------------------------------------
	def setConditional(this, conditional):
		this.conditional = conditional

	#---------------------------------------------------------------------------
	def getConditional(this):
		return this.conditional

	#---------------------------------------------------------------------------
	def setIsInitialIf(this, is_initial_if):
		this.is_initial_if = is_initial_if

	#---------------------------------------------------------------------------
	def setExistsVarNum(this, n):
		this.exists_var_num = n

	#---------------------------------------------------------------------------
	def getExistsTestCount(this):
		count = 0
		if ((this.conditional is not None) and (this.conditional.isExistsTest())):
			count = count + 1
		for else_if_block in this.else_if_blocks:
			count = count + else_if_block.getExistsTestCount()
		return count

	#---------------------------------------------------------------------------
	def getParameterUsageMap(this):
		entire_usage_map = SQLBlock.getParameterUsageMap(this)

		if (this.is_initial_if):
			if ((len(this.else_if_blocks) == 0) or ((len(this.else_if_blocks) > 0) and (this.else_if_blocks[-1].getConditional() is not None))):
				# This is an else if ladder without a terminating ELSE so there's a path
				# through here that skips all of the potential IF/ELSEIF blocks. So we
				# must disregard anything 'learned' from this ladder.
				new_usage_map = {}
				for varname in entire_usage_map.keys():
					new_usage_map[varname] = [False,False]
				return new_usage_map

		for else_if_block in this.else_if_blocks:
			usage_map = else_if_block.getParameterUsageMap()
			for varname in usage_map.keys():
				if (entire_usage_map.has_key(varname)):
					entire_usage_map[varname][0] = entire_usage_map[varname][0] or usage_map[varname][0]
					entire_usage_map[varname][1] = entire_usage_map[varname][1] or usage_map[varname][1]
				else:
					entire_usage_map[varname] = usage_map[varname]
	
		return entire_usage_map

	#---------------------------------------------------------------------------
	def addElseIfBlock(this, else_if_block):
		else_if_block.setIsInitialIf(0)
		this.else_if_blocks.append(else_if_block)

	#---------------------------------------------------------------------------
	# Debug routine
	def dumpResultSets(this, rs_list, depth=0):
		print TSQLParserTools.TabOut(depth, "---[")
		for item in rs_list:
			if (type(item) is types.ListType):
				this.dumpResultSets(item, depth+1)
			else:
				if (isinstance(item, SelectStatement)):
					print TSQLParserTools.TabOut(depth, item.getTableExpr().toTSQLString())
				else:
					print TSQLParserTools.TabOut(depth, str(item))
		print TSQLParserTools.TabOut(depth, "]---")

	#---------------------------------------------------------------------------
	# Result sets for an IF ladder are structured as follows:
	#	-	Each resultset in the IF block is associated with 'sibling'
	#		resultsets in subsequent ELSE-IF or ELSE blocks using a one to
	#		one mapping based on order. So the first rs in the IF is associated
	#		with the first in each subsequent block and so on.
	def validateResultSets(this):
		rs_min = 100000000
		rs_max = -1

		if_rs_list = SQLBlock.getResultSets(this)
		
		rs_min = min(rs_min, len(if_rs_list))
		rs_max = max(rs_max, len(if_rs_list))
		
		for stmt in this.else_if_blocks:
			else_rs_list = stmt.getResultSets()
			rs_min = min(rs_min, len(else_rs_list))
			rs_max = max(rs_max, len(else_rs_list))

		if (rs_min != rs_max):
			# The caller will raise a warning and the conversion will likely produce
			# garbage
			return (rs_min, rs_max)		

		return (rs_min, rs_max)

	#---------------------------------------------------------------------------
	# Result sets for an IF ladder are structured as follows:
	#	-	Each resultset in the IF block is associated with 'sibling'
	#		resultsets in subsequent ELSE-IF or ELSE blocks using a one to
	#		one mapping based on order. So the first rs in the IF is associated
	#		with the first in each subsequent block and so on.
	#---------------------------------------------------------------------------
	def getResultSets(this):
		if (this.is_initial_if):
			if_rs = SQLBlock.getResultSets(this)
			if(if_rs is None):
				if_rs = []

			# cater for the else-if blocks	
			for stmt in this.else_if_blocks:
				else_rs_list = stmt.getResultSets()
				for idx in range(len(else_rs_list)):
					# unmatched if-else blocks
					if (len(else_rs_list) > len(if_rs)):
						if_rs.append(else_rs_list[idx])
					# matches if-else blocks
					else:
						if (type(if_rs[idx]) is not types.ListType):
							tmp = if_rs[idx]
							if_rs[idx] = [tmp]
						if_rs[idx].append(else_rs_list[idx])

			return if_rs
		else:
			return SQLBlock.getResultSets(this)

	#---------------------------------------------------------------------------
	def getResultSetRange(this):
		min_rs_count = 0
		rs_counts = [len(SQLBlock.getResultSets(this))]
		max_rs_count = len(SQLBlock.getResultSets(this))
		for stmt in this.else_if_blocks:
			rs_counts.append(len(stmt.getResultSets()))

		min_rs_count = min(rs_counts)
		max_rs_count = max(rs_counts)

		if ((len(this.else_if_blocks) == 0) or (this.else_if_blocks[-1].conditional is not None)):
			# The last ELSE-IF block is NOT an unconditional (ELSE) block which
			# means that its possible to skip every branch in this ladder. So our
			# minimum resultset count here is actually 0
			min_rs_count = 0
		
		return (min_rs_count, max_rs_count)

	#---------------------------------------------------------------------------
	# Returns None unless the following is true, in which case returns
	# the return type of this block.
	#
	# This is the initial IF statement of the ladder
	# This ladder has an unconditional ELSE block
	# Every path through this ladder (i.e. every IF, ELSEIF or ELSE block)
	# has a RETURN statement
	def getReturnType(this):
		if (this.is_initial_if):
			rt = SQLBlock.getReturnType(this)

			if ((rt is not None) and (len(this.else_if_blocks) > 0)):
				return_type_count = 0
				for stmt in this.else_if_blocks:
					if (stmt.getReturnType() is not None):
						return_type_count = return_type_count + 1
				
				if (return_type_count == len(this.else_if_blocks)):
					# Every ELSE block in the ladder (including the initial IF)
					# has a return type
					last_else = this.else_if_blocks[-1]
					if (last_else.getConditional() is None):
						# Last else is an unconditional ELSE
						return rt
			
			# We only make it this far if one of the conditions isn't satisfied.
			# In this case we simply return None, since there is a way through the
			# ladder without returning
			return None
		else:
			return SQLBlock.getReturnType(this)

	#---------------------------------------------------------------------------
	def getExecStatements(this):
		if_exec_stmts = SQLBlock.getExecStatements(this)
		
		for stmt in this.else_if_blocks:
			else_exec_stmts = stmt.getExecStatements()
			for stmt in else_exec_stmts:
				if_exec_stmts.append(stmt)
		
		return if_exec_stmts

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		if (this.conditional is not None):		# Else blocks without an IF will have this == None
			s = "\n" + TSQLParserTools.TabOut(tabcount, "IF "+this.conditional.toTSQLString())
		else:
			s = ""
		s = s + SQLBlock.toTSQLString(this, tabcount)
		for else_if_block in this.else_if_blocks:
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "ELSE")
			s = s + else_if_block.toTSQLString(tabcount)
		return s

	#---------------------------------------------------------------------------
	def getPLSQLConditional(this, tabcount):
		if (this.conditional is None):
			return ""

		if (this.getExistsTestCount() > 0):
			expr = ExpressionTree(this.conditional.getCurrentBlock())
			expr.addOperand(VariableOperand(Variable(EXISTS_ROW_COUNT+str(this.exists_var_num), "INTEGER")))
			expr.addOperator(Operator("="))
			expr.addOperand(LiteralOperand("1"))
			return expr.toPLSQLString(tabcount)

		return this.conditional.toPLSQLString(tabcount)
		
	#---------------------------------------------------------------------------
	def getPLSQLExistsVariables(this):
		vars = []
		if (this.getExistsTestCount() > 0):
			n = this.getProc().getNextExistsVarNum()
			this.setExistsVarNum(n)
			vars.append(Variable(EXISTS_ROW_COUNT+str(this.exists_var_num), "INTEGER"))
		
		for else_if_block in this.else_if_blocks:
			sub_vars = else_if_block.getPLSQLExistsVariables()
			for var in sub_vars:
				vars.append(var)
		
		return vars

	#---------------------------------------------------------------------------
	def getPLSQLExistsTest(this, tabcount):
		var = "v_"+EXISTS_ROW_COUNT+str(this.exists_var_num)

		s = ""
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "BEGIN")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "SELECT 1 INTO "+var+" FROM DUAL WHERE")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+2, this.conditional.toPLSQLString(tabcount)+";")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "EXCEPTION")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "WHEN NO_DATA_FOUND THEN "+var+" := 0;")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "END;")
		return s

	#---------------------------------------------------------------------------
	# This is a bit messy but should cater properly for
	#		IF EXISTS
	#		ELSE EXISTS
	#		END
	#
	def getPLSQLPreamble(this, tabcount=1):
		# Only the 'master' if performs the translation since we need to
		# insert variable declarations up front
		
		s = ""

		if (this.getExistsTestCount() > 0):
			s = s + this.getPLSQLExistsTest(tabcount)
		
		for else_if_block in this.else_if_blocks:
			s = s + else_if_block.getPLSQLPreamble(tabcount)
			
		if (s != ""):
			s = s + "\n"	# For good measure

		return s

	#---------------------------------------------------------------------------
	def getPLSQLBlockBeginString(this, tabcount):
		return ""

	#---------------------------------------------------------------------------
	def getPLSQLBlockEndString(this, tabcount):
		if ((this.is_initial_if == 1) and (len(this.else_if_blocks) == 0)):
			# We're the initial IF and there's no IF-ELSE ladder, so we want to
			# end the if
			return "\n" + TSQLParserTools.TabOut(tabcount, "END IF;")
			
		return ""

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = ""
		add_end = 0
		if (this.is_initial_if == 1):
			s = s + this.getPLSQLPreamble(tabcount)

		if (this.is_initial_if == 1):
			# We're the initial IF block
			ifs = "IF "
		else:
			# We are an ELSE or an ELSE IF block
			if (this.conditional is not None):
				ifs = "ELSIF "
			else:
				ifs = "ELSE"

		s = "\n" + s + TSQLParserTools.TabOut(tabcount, ifs)
		if (this.conditional is not None):
			s = s + this.getPLSQLConditional(tabcount)+" THEN"

		s = s + SQLBlock.toPLSQLString(this, tabcount)	

		if (len(this.else_if_blocks) > 0):
			add_end = 1
			
		for else_if_block in this.else_if_blocks:
			s = s + else_if_block.toPLSQLString(tabcount)

			
		if ( this.is_initial_if == 1 and add_end == 1):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount,"END IF;")
		#s = s + this.getPLSQLBlockEndString(1)
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		if (this.conditional is not None):		# Else blocks without an IF will have this == None
			if( this.is_initial_if == 1 ):   #initial IF 
				s = "\n" + TSQLParserTools.TabOut(tabcount, "IF "+this.conditional.toDB2String())
			else:		#elseif statements
				s = "IF "
				s = s + TSQLParserTools.TabOut(tabcount, this.conditional.toDB2String())
			s = s + " THEN"+SQLBlock.toDB2String(this, tabcount)  
		else: #else statements
			s = ""
			s = s + SQLBlock.toDB2String(this, tabcount)

		for else_if_block in this.else_if_blocks:
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "ELSE")
			s = s + else_if_block.toDB2String(tabcount)
	
		if( this.is_initial_if == 1 ):
			s = s +"\n"+TSQLParserTools.TabOut(tabcount,"END IF;")
	
		return s

	#---------------------------------------------------------------------------
	def appendLineSeparator(this):
		return 1

###############################################################################

class WhileStatement(SQLBlock):
	#---------------------------------------------------------------------------
	def __init__(this, outer_block):
		SQLBlock.__init__(this, outer_block, 0)
		this.conditional = None
		
	#---------------------------------------------------------------------------
	# Since a WHILE loop is never guaranteed to execute, we can't let it
	# influence our usage map
	def getParameterUsageMap(this):
		entire_usage_map = SQLBlock.getParameterUsageMap(this)

		new_usage_map = {}
		for varname in entire_usage_map.keys():
			new_usage_map[varname] = [False,False]
		return new_usage_map

	#---------------------------------------------------------------------------
	def setConditional(this, conditional):
		this.conditional = conditional

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "WHILE "+this.conditional.toTSQLString())
		s = s + SQLBlock.toTSQLString(this, tabcount)
		return s

	#---------------------------------------------------------------------------
	def getPLSQLBlockEndString(this, tabcount):
		return "\n" + TSQLParserTools.TabOut(tabcount, "END LOOP;")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = "";
		if ( this.labelname is not None):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, this.labelname+":")
		s = "\n" + TSQLParserTools.TabOut(tabcount, "WHILE "+this.conditional.toPLSQLString()+" LOOP")
		s = s + SQLBlock.toPLSQLString(this, tabcount)
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = "";
		if ( this.labelname is not None ):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, this.labelname+":")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "WHILE "+this.conditional.toDB2String() + "DO")
		s = s + SQLBlock.toDB2String(this, tabcount)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount,"END WHILE;") 
		return s

	#---------------------------------------------------------------------------
	def appendLineSeparator(this):
		return 1

###############################################################################

class ReturnStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, expr):
		SQLObject.__init__(this)
		this.expr = expr

	#---------------------------------------------------------------------------
	def getPLSQLReturnType(this):
		rt = this.getReturnType()
		if (rt is not None):
			return EXPRESSION_TYPE_DATA_TYPE_MAP_ORACLE[rt]
		return None

	#---------------------------------------------------------------------------
	def getDB2ReturnType(this):
		rt = this.getReturnType()
		if (rt is not None):
			return EXPRESSION_TYPE_DATA_TYPE_MAP_DB2[rt]
		return None

	#---------------------------------------------------------------------------
	def getReturnType(this):
		if (this.expr is None):
			return EXPRESSION_TYPE_VOID
		return this.expr.getType()

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		expr_str = ""
		if (this.expr is not None):
			expr_str = this.expr.toTSQLString()
		return "\n" + TSQLParserTools.TabOut(tabcount, "RETURN "+expr_str)

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		expr_str = ""
		if (this.expr is not None):
			expr_str = this.expr.toDB2String()
		else:
			# we always have to return a value for db2 (0 = succes)
			expr_str = "0"
		return "\n" + TSQLParserTools.TabOut(tabcount, "RETURN "+expr_str) +";"

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		expr_str = ""
		if (this.expr is not None):
			expr_str = " " + this.expr.toPLSQLString()
		return "\n" + TSQLParserTools.TabOut(tabcount, "RETURN"+expr_str) + ";" 

###############################################################################

class WaitForStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this):
		SQLObject.__init__(this)
		this.delay = 0
		this.time = 0
		this.datetime_expr = None

	#---------------------------------------------------------------------------
	def setDateTimeExpression(this, expr):
		if (expr.getType() != EXPRESSION_TYPE_DATETIME):
			raise InvalidArgType("WAITFOR", expr.getType(), EXPRESSION_TYPE_DATETIME)
		
		this.datetime_expr = expr

	#---------------------------------------------------------------------------
	def setDelay(this, delay_expr):
		this.delay = 1
		this.setDateTimeExpression(delay_expr)

	#---------------------------------------------------------------------------
	def setTime(this, time_expr):
		this.time = 1
		this.setDateTimeExpression(time_expr)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		if (this.delay == 1):
			raise Unimplemented(
				"WAITFOR DELAY <datetime>",
				"Use the platform dependent procedure PDP_SLEEP <ms>.")

		if (this.time == 1):
			raise Unimplemented(
				"WAITFOR TIME <datetime>",
				"Don't use it. This is a dumb feature.")

		#s = TSQLParserTools.TabOut(tabcount, "WAITFOR")
		#if (this.delay == 1):
		#	s = s + " DELAY " + this.datetime_expr.toTSQLString()
		#if (this.time == 1):
		#	s = s + " TIME " + this.datetime_expr.toTSQLString()
		#return s
		
	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		if (this.delay == 1):
			raise Unimplemented(
				"WAITFOR DELAY <datetime>",
				"Use the platform dependent procedure PDP_SLEEP <ms>.")

		if (this.time == 1):
			raise Unimplemented(
				"WAITFOR TIME <datetime>",
				"Don't use it. This is a dumb feature.")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		if (this.delay == 1):
			raise Unimplemented(
				"WAITFOR DELAY <datetime>",
				"Use the platform dependent function PDP_SLEEP <ms>.")

		if (this.time == 1):
			raise Unimplemented(
				"WAITFOR TIME <datetime>",
				"Don't use it. This is a dumb feature.")

###############################################################################

class BreakStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this):
		SQLObject.__init__(this)
		this.labelname = None
	
	#---------------------------------------------------------------------------
	def setLabelName(this, name):
		 this.labelname = name	

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "BREAK")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		#return TSQLParserTools.TabOut(tabcount, "EXIT "+this.labelname + ";")
		return "\n" + TSQLParserTools.TabOut(tabcount, "EXIT;")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "LEAVE "+this.labelname + ";")

###############################################################################

class ContinueStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this):
		SQLObject.__init__(this)
		this.labelname = None
	
	#---------------------------------------------------------------------------
	def setLabelName(this, name):
		 this.labelname = name	

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "CONTINUE")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "GOTO "+this.labelname + ";")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "ITERATE "+this.labelname + ";")

###############################################################################

class TransactionStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, name=None):
		SQLObject.__init__(this)
		this.name = name

	#---------------------------------------------------------------------------
	def getName(this):
		return this.name
		
	#---------------------------------------------------------------------------
	def appendLineSeparator(this):
		return 1

###############################################################################

class BeginTransactionStatement(TransactionStatement):
	#---------------------------------------------------------------------------
	def __init__(this, name=None):
		TransactionStatement.__init__(this, name)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "BEGIN TRANSACTION")
		if (this.getName() is not None):
			s = s + " "+this.getName()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		if (this.getName() is not None):
			s = "\n" + TSQLParserTools.TabOut(tabcount, "SET TRANSACTION '"+this.getName()+"';")
		else:
			s = "\n" + TSQLParserTools.TabOut(tabcount, "-- EXPLICIT TRANSACTION BEGINS")
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "-- EXPLICIT TRANSACTION BEGINS")
		return s

###############################################################################

class RollbackTransactionStatement(TransactionStatement):
	#---------------------------------------------------------------------------
	def __init__(this, name=None):
		TransactionStatement.__init__(this, name)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "ROLLBACK TRANSACTION")
		if (this.getName() is not None):
			s = s + " "+this.getName()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "ROLLBACK WORK;")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "ROLLBACK WORK;")

###############################################################################

class CommitTransactionStatement(TransactionStatement):
	#---------------------------------------------------------------------------
	def __init__(this, name=None):
		TransactionStatement.__init__(this, name)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "COMMIT TRANSACTION")
		if (this.getName() is not None):
			s = s + " "+this.getName()
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "COMMIT WORK;")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "COMMIT WORK;")

###############################################################################

class DeclaredCursorStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, cursor):
		SQLObject.__init__(this)
		this.cursor = cursor

	#---------------------------------------------------------------------------
	def getCursor(this):
		return this.cursor

	#---------------------------------------------------------------------------
	def appendLineSeparator(this):
		return 1

###############################################################################

class DeclaredCursorDeclarationStatement(DeclaredCursorStatement):
	#---------------------------------------------------------------------------
	def __init__(this, cursor):
		DeclaredCursorStatement.__init__(this, cursor)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return this.getCursor().toTSQLString(tabcount)

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return ""

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return ""

###############################################################################

class OpenDeclaredCursorStatement(DeclaredCursorStatement):
	#---------------------------------------------------------------------------
	def __init__(this, cursor):
		DeclaredCursorStatement.__init__(this, cursor)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "OPEN "+this.getCursor().getName())

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + this.getCursor().toPLSQLString(tabcount)

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = ""
		cursor = this.getCursor()
		if cursor.requiresDynamicSql():
			#This cursor requires dynamic sql
			#In order for the stored procedure to compile we need to use a PREPARED statement.
			s = "\n" + TSQLParserTools.TabOut(tabcount, "SET " + cursor.getPrepStmtStringvarName() + " = ")
			s = s + "'" + cursor.select_statement.toDB2DeclarationString(tabcount+1)[0:-1] + "'" + ";"
			
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "PREPARE " + cursor.getPrepStmtName() + " FROM " + cursor.getPrepStmtStringvarName() + ";")
		
		s = s + "\n" + TSQLParserTools.TabOut(tabcount, "OPEN "+this.getCursor().getName()+";")
		return s

###############################################################################

class CloseDeclaredCursorStatement(DeclaredCursorStatement):
	#---------------------------------------------------------------------------
	def __init__(this, cursor):
		DeclaredCursorStatement.__init__(this, cursor)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "CLOSE "+this.getCursor().getName())

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "CLOSE "+this.getCursor().getName()+";")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "CLOSE "+this.getCursor().getName()+";")

###############################################################################

class DeallocateDeclaredCursorStatement(DeclaredCursorStatement):
	#---------------------------------------------------------------------------
	def __init__(this, cursor):
		DeclaredCursorStatement.__init__(this, cursor)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "DEALLOCATE "+this.getCursor().getName())

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "-- Implicit cursor deallocation for "+this.getCursor().getName())

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "-- Implicit cursor deallocation for "+this.getCursor().getName())

###############################################################################

class FetchStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, block, cursor, transient=False):
		SQLObject.__init__(this)
		this.block = block
		this.cursor = cursor
		this.transient = transient
		this.variables = []
		this.position = "NEXT"

	#---------------------------------------------------------------------------
	def setPosition(this, pos):
		this.position = pos

	#---------------------------------------------------------------------------
	# variable_list may be a list of names, or of Variable instances
	# or a mixture of both
	def setTargetVariables(this, variable_list):
		for variable in variable_list:
			if (not isinstance(variable, Variable)):
				variable = this.block.getVariableByName(variable[1:])
			this.variables.append(variable)

	#---------------------------------------------------------------------------
	def getTSQLDeclaration(this, tabcount):
		return "\n" + TSQLParserTools.TabOut(tabcount, "FETCH "+this.position+" FROM "+this.cursor.getName())

	#---------------------------------------------------------------------------
	def getTSQLIntoClause(this, tabcount):
		s = " INTO\n"
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.variables)
		for variable in this.variables:
			s = s + tabs + variable.toTSQLVariable()
			count = count - 1
			if count > 0:
				s = s + ",\n"
		return s

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return this.getTSQLDeclaration(tabcount) + this.getTSQLIntoClause(tabcount)

	#---------------------------------------------------------------------------
	def getPLSQLDeclaration(this, tabcount):
		return "\n" + TSQLParserTools.TabOut(tabcount, "FETCH "+this.cursor.getName())

	#---------------------------------------------------------------------------
	def getPLSQLIntoClause(this, tabcount):
		s = " INTO\n"
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.variables)
		for variable in this.variables:
			s = s + tabs + variable.toPLSQLVariable()
			count = count - 1
			if count > 0:
				s = s + ",\n"
		return s

	#---------------------------------------------------------------------------
	def getPLSQLSetupFetchStatus(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount,"IF ( ") + this.cursor.getName()
		s = s + "%FOUND ) THEN"
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1,"vg_fetch_status := 0;")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount,"ELSE") 	
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1,"vg_fetch_status := 1;")
		s = s + "\n" + TSQLParserTools.TabOut(tabcount,"END IF;")
		return s	

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = this.getPLSQLDeclaration(tabcount) + this.getPLSQLIntoClause(tabcount) + ";"
		if (not this.transient):
			s = s + this.getPLSQLSetupFetchStatus(tabcount)
		return s	

	#---------------------------------------------------------------------------
	def getDB2Declaration(this, tabcount):
		return "\n" + TSQLParserTools.TabOut(tabcount, "FETCH "+this.cursor.getName())

	#---------------------------------------------------------------------------
	def getDB2IntoClause(this, tabcount):
		s = " INTO\n"
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.variables)
		for variable in this.variables:
			s = s + tabs + variable.toDB2Variable()
			count = count - 1
			if count > 0:
				s = s + ",\n"
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = this.getDB2Declaration(tabcount) + this.getDB2IntoClause(tabcount) + ";"
		if (not this.transient):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount,"SET vg_fetch_status = SQLCODE;")
		return s

###############################################################################

class RaiseErrorStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, msg_expr, severity_expr, state_expr):
		SQLObject.__init__(this)
		this.msg_expr = msg_expr
		this.severity_expr = severity_expr
		this.state_expr = state_expr

		if (this.msg_expr.getType() != EXPRESSION_TYPE_STRING):
			raise InvalidArgType("RAISERROR", this.msg_expr.getType(), EXPRESSION_TYPE_STRING)

		if (this.severity_expr.getType() != EXPRESSION_TYPE_NUMERIC):
			raise InvalidArgType("RAISERROR", this.severity_expr.getType(), EXPRESSION_TYPE_NUMERIC)

		if (this.state_expr.getType() != EXPRESSION_TYPE_NUMERIC):
			raise InvalidArgType("RAISERROR", this.state_expr.getType(), EXPRESSION_TYPE_NUMERIC)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "RAISERROR(")
		s = s + this.msg_expr.toTSQLString()
		if (this.severity_expr is not None):
			s = s + ", "+this.severity_expr.toTSQLString()
			if (this.state_expr is not None):
				s = s + ", "+this.state_expr.toTSQLString()
		s = s + ")"
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "RAISE_APPLICATION_ERROR(")
		s = s + "-20000, "
		s = s + this.msg_expr.toPLSQLString()
		s = s + ");"
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "SIGNAL SQLSTATE ")
		s = s + "'POST1' "
		s = s + "SET MESSAGE_TEXT="
		s = s + this.msg_expr.toDB2String()
		s = s + ";"
		return s

###############################################################################

class PrintStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, msg_expr):
		SQLObject.__init__(this)
		this.msg_expr = msg_expr

		if (this.msg_expr.getType() != EXPRESSION_TYPE_STRING):
			raise InvalidArgType("PRINT", this.msg_expr.getType(), EXPRESSION_TYPE_STRING)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "PRINT "+this.msg_expr.toTSQLString())

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "-- UNIMPLEMENTED: PLSQL EQUIVALENT FOR PRINT")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "-- UNIMPLEMENTED: DB2 EQUIVALENT FOR PRINT")
	

###############################################################################

class Variable(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, name, type, size=None):
		SQLObject.__init__(this)
		this.name = name
		this.data_type = DataTypeOperand(type, size)
		this.is_used_as_output_parameter = False

	#---------------------------------------------------------------------------
	def setIsUsedAsOutputParameter(this):
		this.is_used_as_output_parameter = True

	#---------------------------------------------------------------------------
	def isUsedAsOutputParameter(this):
		return this.is_used_as_output_parameter

	#---------------------------------------------------------------------------
	def getName(this):
		return this.name

	#---------------------------------------------------------------------------
	def getDataType(this):
		return this.data_type

	#---------------------------------------------------------------------------
	def getType(this):
		return this.data_type.getType()

	#---------------------------------------------------------------------------
	def isLocalVariable(this):
		if (this.data_type.render_size == 0):
			return False
		else:
			return True
	#---------------------------------------------------------------------------
	def cloneAsVariable(this, newname=None):
		n = this.name
		if (newname is not None):
			n = newname
		return Variable(n, this.data_type.getTSQLType(), this.data_type.getTSQLTypeSize())

	#---------------------------------------------------------------------------
	def toTSQLVariable(this):
		return "@"+this.getName()

	#---------------------------------------------------------------------------
	def toPLSQLVariable(this):
		return "v_"+this.getName()

	#---------------------------------------------------------------------------
	def toDB2Variable(this):
		return "v_"+this.getName()

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return TSQLParserTools.RightPad(this.toTSQLVariable(), 30, ' ')+" "+this.data_type.toTSQLString()

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return TSQLParserTools.RightPad(this.toPLSQLVariable(), 30, ' ')+" "+this.data_type.toPLSQLString()

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return TSQLParserTools.RightPad(this.toDB2Variable(), 30, ' ')+" "+this.data_type.toDB2String()

###############################################################################

class ParameterVariable(Variable):
	#---------------------------------------------------------------------------
	def __init__(this, name, type, size=None):
		Variable.__init__(this, name, type, size)
		this.inp = 0
		this.out = 0
		this.default = None
		this.getDataType().setRenderSize(0)
		
		this.lr_pool = 1
		this.is_lvalue = -1
		this.is_rvalue = -1

	#---------------------------------------------------------------------------
	def setDefaultValue(this, value):
		this.default = value

	#---------------------------------------------------------------------------
	def getNextPoolValue(this):
		v = this.lr_pool
		this.lr_pool = this.lr_pool + 1
		return v
		
	#---------------------------------------------------------------------------
	def flagAsLValue(this):
		this.is_lvalue = this.getNextPoolValue()

	#---------------------------------------------------------------------------
	def flagAsRValue(this):
		this.is_rvalue = this.getNextPoolValue()

	#---------------------------------------------------------------------------
	def appearsAsLValue(this):
		return this.is_lvalue != -1

	#---------------------------------------------------------------------------
	def appearsAsRValue(this):
		return this.is_rvalue != -1

	#---------------------------------------------------------------------------
	def setInputParam(this):
		this.inp = 1

	#---------------------------------------------------------------------------
	def isInputParam(this):
		return((this.inp == 1) and (this.out == 0))

	#---------------------------------------------------------------------------
	def isOutputParam(this):
		return((this.inp == 0) and (this.out == 1))

	#---------------------------------------------------------------------------
	def isInputOutputParam(this):
		return((this.inp == 1) and (this.out == 1))

	#---------------------------------------------------------------------------
	def setOutputParam(this):
		this.out = 1

	#---------------------------------------------------------------------------
	def getTSQLDefaultValueString(this):
		if this.default is not None:
			return " = "+this.default.toTSQLString()
		return ""

	#---------------------------------------------------------------------------
	def toTSQLParameter(this, proc):
		t = TSQLParserTools.RightPad(Variable.toTSQLString(this), 20, ' ')+this.getTSQLDefaultValueString()
		if (this.out == 1):
			t = t + " OUTPUT"
		return t

	#---------------------------------------------------------------------------
	def toPLSQLParamVariable(this):
		vname = Variable.toPLSQLVariable(this)
		if (this.isInputParam() and this.appearsAsLValue()):
			vname = "i" + vname
		return vname

	#---------------------------------------------------------------------------
	def getPLSQLDefaultValueString(this):
		# IN & OUT parameters can't have default values. We don't render the default
		# value. (The parser will issue a warning for this case.)
		if ((this.out == 0) and (this.default is not None)):
			return " DEFAULT "+this.default.toPLSQLString()
		return ""

	#---------------------------------------------------------------------------
	def toPLSQLParameter(this, proc):
		if (this.out == 0):
			in_out = ""		# Implicit IN
		else:
			# SQLServer treats OUT parameters as INOUT parameters, so we do the
			# same on PLSQL to be consistent
			in_out = "IN OUT"
		
		# Pad the usage modifier out
		in_out = TSQLParserTools.RightPad(in_out, 8, ' ')

		vname = this.toPLSQLParamVariable()
		t = TSQLParserTools.RightPad(vname, 30, ' ')+" "+in_out+" "+this.getDataType().toPLSQLString()
		t = t + this.getPLSQLDefaultValueString()
		return t

	#---------------------------------------------------------------------------
	def toDB2ParamVariable(this):
		vname = Variable.toDB2String(this)
		if (this.isInputParam() and this.appearsAsLValue()):
			vname = "i" + vname
		return vname

	#---------------------------------------------------------------------------
	def getDB2ParamVariableName(this):
		vname = Variable.toDB2Variable(this)
		if (this.isInputParam() and this.appearsAsLValue()):
			vname = "i" + vname
		return vname

	#---------------------------------------------------------------------------
	def getDB2DefaultValueString(this):
		if this.default is not None:
			return " = "+this.default.toDB2String()
		return ""

	#---------------------------------------------------------------------------
	def toDB2Parameter(this, proc):
		if (isinstance(proc, StoredProc)):
			if (this.out == 0):
				in_out = "IN"
			else:
				# SQLServer treats OUT parameters as INOUT parameters, so we do the
				# same on DB2 to be consistent
				in_out = "INOUT"
		else:
			in_out = ""
		
		# Pad the usage modifier out
		in_out = TSQLParserTools.RightPad(in_out, 8, ' ')

		t = in_out
		t = t + TSQLParserTools.RightPad(this.toDB2ParamVariable(), 20, ' ')   #+this.getDB2DefaultValueString()
		
		return t

	#---------------------------------------------------------------------------
	def __str__(this):
		return "ParameterVariable["+this.name+" inp="+str(this.inp)+"; out="+str(this.out)+"; lvalue="+str(this.is_lvalue)+"; rvalue="+str(this.is_rvalue)+"]"

###############################################################################

class DDLStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this):
		SQLObject.__init__(this)
		return

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		raise AbstractMethod(this, "toTSQLString")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		raise AbstractMethod(this, "toPLSQLString")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		raise AbstractMethod(this, "toDB2String")

###############################################################################

class TruncateTableStatement(DDLStatement):
	#---------------------------------------------------------------------------
	def __init__(this, name):
		DDLStatement.__init__(this)
		this.name = name

	#---------------------------------------------------------------------------
	def getTableName(this):
		return this.name

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "TRUNCATE TABLE "+this.name + ";")

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "TRUNCATE TABLE "+this.name)

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "CALL SYSPROC.ADMIN_CMD('IMPORT FROM /dev/null OF DEL REPLACE INTO '"+this.name+"');")

###############################################################################

class DropTableStatement(DDLStatement):
	#---------------------------------------------------------------------------
	def __init__(this, name):
		DDLStatement.__init__(this)
		this.name = name

	#---------------------------------------------------------------------------
	def getTableName(this):
		return this.name

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		#dont drop oracle temporary tables
		if( this.name[0] == "#" ):
			return ""
		else:
			raise AbstractMethod(this, "toPLSQLString")

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return TSQLParserTools.TabOut(tabcount, "DROP TABLE "+this.name)

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		#dont drop db2 temporary tables
		if( this.name[0] == "#" ):
			return ""
		else:
			return TSQLParserTools.TabOut(tabcount, "DROP TABLE "+this.name + ";")

###############################################################################

class DropViewStatement(DDLStatement):
	#---------------------------------------------------------------------------
	def __init__(this, name):
		DDLStatement.__init__(this)
		this.name = name

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return TSQLParserTools.TabOut(tabcount, "DROP VIEW "+this.name)

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return TSQLParserTools.TabOut(tabcount, "DROP VIEW "+this.name+";")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return TSQLParserTools.TabOut(tabcount, "DROP VIEW "+this.name + ";")

###############################################################################

class GrantStatement(DDLStatement):
	#---------------------------------------------------------------------------
	def __init__(this, rights, grantee, parent_object=None):
		DDLStatement.__init__(this)

		this.rights = rights
		this.grantee = grantee
		this.parent_object = parent_object

	#---------------------------------------------------------------------------
	def getRights(this):
		return this.rights

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + TSQLParserTools.TabOut(tabcount, "GRANT ")
		s = s + TSQLParserTools.RightPad(string.join(this.rights, ", "), 35, ' ')
		s = s +" ON "+this.parent_object.getUnqualifiedName() +" TO "+this.grantee
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return this.toTSQLString()
	
	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		object_type = ""
		
		if (isinstance(this.parent_object, StoredProc)):
			object_type = "PROCEDURE" 
		elif (isinstance(this.parent_object, Function)):
			object_type = "FUNCTION"
		else:
			object_type = "TABLE"
		
		s = "\n" + TSQLParserTools.TabOut(tabcount, "GRANT ")
		s = s + TSQLParserTools.RightPad(string.join(this.rights, ", "), 35, ' ') 
		s = s +" ON " + object_type + " "
		s = s + this.parent_object.getUnqualifiedName() +" TO "+this.grantee + ";"
		
		return s

	#---------------------------------------------------------------------------
	def toDB2400String(this, tabcount=1):
		return this.toDB2String(tabcount)	

###############################################################################

# Base class for Select, Insert, Update, Delete to minimize duplicated code
class MultiRowStatement(SQLObjectWithID):
	JOIN_TYPES = \
		{
			"CROSS JOIN"			: 1,
			"LEFT JOIN"				: 1,
			"LEFT OUTER JOIN"		: 1,
			"RIGHT JOIN"			: 1,
			"RIGHT OUTER JOIN"	: 1,
			"INNER JOIN"			: 1,
			"JOIN"					: 1
		}

	#---------------------------------------------------------------------------
	def __init__(this, block):
		SQLObjectWithID.__init__(this)
		this.source_expr_list = None
		this.order_by_column_tuples = None
		this.group_by_columns = None
		this.where_condition = None
		this.having_condition = None
		this.block = block

		this.source_table_expr = None
		this.compact = 0
		this.argument_to_predicate = False

	#---------------------------------------------------------------------------
	def getProc(this):
		#this case occurs for Views	
		if( this.block == None ):
			return None
		# all others
		else:
			return this.block.getProc()

	#---------------------------------------------------------------------------
	def setSourceExprList(this, expr_list):
		this.source_expr_list = expr_list

	#---------------------------------------------------------------------------
	def setArgumentToPredicate(this, value):
		this.argument_to_predicate = value

	#---------------------------------------------------------------------------
	def isArgumentToPredicate(this):
		return this.argument_to_predicate

	#---------------------------------------------------------------------------
	def setTableExpression(this, table_expr):
		this.source_table_expr = table_expr

	#---------------------------------------------------------------------------
	def getTableExpression(this):
		return this.source_table_expr

	#---------------------------------------------------------------------------
	def setOrderByColumns(this, column_tuples):
		this.order_by_column_tuples = column_tuples

	#---------------------------------------------------------------------------
	def hasOrderByClause(this):
		if (this.order_by_column_tuples is None):
			return False
		else:
			return True

	#---------------------------------------------------------------------------
	def setWhereConditional(this, conditional_expr):
		this.where_condition = conditional_expr

	#---------------------------------------------------------------------------
	def setGroupByColumns(this, cols):
		this.group_by_columns = cols

	#---------------------------------------------------------------------------
	def setHavingConditional(this, conditional_expr):
		this.having_condition = conditional_expr

	#---------------------------------------------------------------------------
	def setAssignmentList(this, lval_expr_tuples):
		lval_names = []
		exprs = []
		
		for (lval,expr) in lval_expr_tuples:
			lval_names.append(lval)
			exprs.append(expr)
		
		this.setSourceExprList(exprs)
		this.setAssignmentTargets(lval_names)

	#---------------------------------------------------------------------------
	def setAssignmentTargets(this, variable_names):
		raise AbstractMethod(this, "setAssignmentTargets")

	#---------------------------------------------------------------------------
	def getWhereConditional(this):
		return this.where_condition

	#---------------------------------------------------------------------------
	def generatesRowCount(this):
		return True

	#---------------------------------------------------------------------------
	def getTSQLSelectClause(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "SELECT\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)
		for expr in this.source_expr_list:
			t = t + tabs + expr.toTSQLString()
			count = count - 1
			if count > 0:
				t = t + ",\n"
		return t

	#---------------------------------------------------------------------------
	def getTSQLFromClause(this, tabcount):
		if (this.getTableExpression() is None):
			return ""
		
		t = "\n" + TSQLParserTools.TabOut(tabcount, "FROM\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.getTableExpression().toTSQLString(tabcount+1))
		return t
		
	#---------------------------------------------------------------------------
	def getTSQLWhereClause(this, tabcount):
		if (this.where_condition is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "WHERE\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.where_condition.toTSQLString())
		return t

	#---------------------------------------------------------------------------
	def getTSQLOrderByClause(this, tabcount):
		if (this.order_by_column_tuples is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "ORDER BY\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.order_by_column_tuples)
		for (col_expr,order) in this.order_by_column_tuples:
			t = t + tabs + col_expr.toTSQLString() + " " +order
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getTSQLGroupByClause(this, tabcount):
		if (this.group_by_columns is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "GROUP BY\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.group_by_columns)
		for col_expr in this.group_by_columns:
			t = t + tabs + col_expr.toTSQLString()
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getTSQLHavingClause(this, tabcount):
		if (this.having_condition is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "HAVING\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.having_condition.toTSQLString())
		return t

	#---------------------------------------------------------------------------
	def getPLSQLFromClause(this, tabcount):
		if (this.getTableExpression() is None):
			return "\n" + TSQLParserTools.TabOut(tabcount, "FROM DUAL")
		
		t = "\n" + TSQLParserTools.TabOut(tabcount, "FROM\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.getTableExpression().toPLSQLString(tabcount+1))
		return t

	#---------------------------------------------------------------------------
	def getPLSQLWhereClauseCondition(this, tabcount):
		if (this.where_condition is None):
			return None
		return this.where_condition.toPLSQLString()

	#---------------------------------------------------------------------------
	def getPLSQLWhereClause(this, tabcount):
		where_cond_expr = this.getPLSQLWhereClauseCondition(tabcount)
		if (where_cond_expr is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "WHERE\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, where_cond_expr)
		return t

	#---------------------------------------------------------------------------
	def getPLSQLGroupByClause(this, tabcount):
		if (this.group_by_columns is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "GROUP BY\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.group_by_columns)
		for col_expr in this.group_by_columns:
			t = t + tabs + col_expr.toPLSQLString()
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getPLSQLHavingClause(this, tabcount):
		if (this.having_condition is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "HAVING\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.having_condition.toPLSQLString())
		return t

	#---------------------------------------------------------------------------
	def getDB2SelectClause(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "SELECT\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)
		for expr in this.source_expr_list:
			t = t + tabs + expr.toDB2String()
			count = count - 1
			if count > 0:
				t = t + ",\n"
		return t

	#---------------------------------------------------------------------------
	def getDB2FromClause(this, tabcount):
		if (this.getTableExpression() is None):
			return "\n" + TSQLParserTools.TabOut(tabcount, "FROM SYSIBM.SYSDUMMY1")
	
		s = this.getTableExpression().toDB2String(tabcount+1)
		
		# Remove any top level brackets which might be present because of
		# a complex join expressions. DB2 doesn't like these.
		s = s.strip()
		if (s[0] == "(" and s[-1] == ")"):
			s = s[1:-1]

		t = "\n" + TSQLParserTools.TabOut(tabcount, "FROM\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, s)
		return t
		
	#---------------------------------------------------------------------------
	def getDB2WhereClause(this, tabcount):
		if (this.where_condition is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "WHERE\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.where_condition.toDB2String())
		return t

	#---------------------------------------------------------------------------
	def getDB2OrderByClause(this, tabcount):
		if (this.order_by_column_tuples is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "ORDER BY\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.order_by_column_tuples)
		for (col_expr,order) in this.order_by_column_tuples:
			t = t + tabs + col_expr.toDB2String() + " " +order
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getDB2GroupByClause(this, tabcount):
		if (this.group_by_columns is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "GROUP BY\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.group_by_columns)
		for col_expr in this.group_by_columns:
			t = t + tabs + col_expr.toDB2String()
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getDB2HavingClause(this, tabcount):
		if (this.having_condition is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "HAVING\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.having_condition.toDB2String())
		return t

	#---------------------------------------------------------------------------
	# This returns an appropriate FOR UPDATE clause for a query.
	def getDB2UpdateClause(this, tabcount):
		if( isinstance(this,SelectIntoStatement) ):
			return ""
		if (this.getTableExpression() is not None ):
			if (this.getTableExpression().requiresUpdateLock()):
				return "\n" + TSQLParserTools.TabOut(tabcount, "FOR UPDATE")
		return ""
		
	#---------------------------------------------------------------------------
	# This returns an appropriate WITH [RR|RS|CS|UR] clause for a query.
	def getDB2IsolationClause(this, tabcount):
		if (this.getTableExpression() is not None):
			if (this.getTableExpression().requiresHoldLock() and not this.isArgumentToPredicate()):
				# HOLDLOCK == SERIALIZABLE == REPEATABLE READ
				return "\n" + TSQLParserTools.TabOut(tabcount, "WITH RR")
			if (this.getTableExpression().requiresNoLock() and not this.isArgumentToPredicate()):
				# NOLOCK == READ UNCOMMITED == UNCOMMITED READ
				return "\n" + TSQLParserTools.TabOut(tabcount, "WITH UR")
		return ""
		
	#---------------------------------------------------------------------------
	def appendLineSeparator(this):
		return "\n" != ""

###############################################################################

class SetStatement(MultiRowStatement):
	#---------------------------------------------------------------------------
	def __init__(this, proc):
		MultiRowStatement.__init__(this, proc)
		this.target_variables = []
		this.source_expr_list = None
		this.flag_name = None
		this.flag_on = None

	#---------------------------------------------------------------------------
	def setSourceExprList(this, expr_list):
		this.source_expr_list = expr_list

	#---------------------------------------------------------------------------
	def setAssignmentTargets(this, target_names):
		for var_name in target_names:
			variable = this.getProc().getVariableByName(var_name[1:])
			this.target_variables.append(variable)

	#---------------------------------------------------------------------------
	def setSQLServerFlag(this, flag, on):
		this.flag_name = flag
		this.flag_on = on

	#---------------------------------------------------------------------------
	def isFlagOn(this):
		if (this.flag_on == "ON"):
			return True
		else:
			return False
	
	#---------------------------------------------------------------------------
	def generatesRowCount(this):
		return False

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "SET ")
		
		if (this.flag_name is None):
			# This should really only ever be one pair but we're 'reusing' code :-)
			count = len(this.source_expr_list)
			for idx in range(0,count):
				variable = this.target_variables[idx]
				expr = this.source_expr_list[idx]
				t = t + variable.toTSQLVariable() + " = " +expr.toTSQLString()
		else:
			t = t + this.flag_name
			t = t + " " + this.flag_on
		return t

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		if (this.flag_name is None):
			# This should really only ever be one pair but we're 'reusing' code :-)
			count = len(this.source_expr_list)
			t = ""
			for idx in range(0,count):
				variable = this.target_variables[idx]
				expr = this.source_expr_list[idx]
				t = t + "\n" + TSQLParserTools.TabOut(tabcount, variable.toPLSQLVariable())
				t = t + " := " + expr.toPLSQLString() + ";"
			return t
		else:
			return "\n" + TSQLParserTools.TabOut(tabcount, "-- UNIMPLEMENTED ->  SET " + this.flag_name + " " + this.flag_on)

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "SET ")
		if (this.flag_name is None):
			# This should really only ever be one pair but we're 'reusing' code :-)
			count = len(this.source_expr_list)
			for idx in range(0,count):
				variable = this.target_variables[idx]
				expr = this.source_expr_list[idx]
				t = t + variable.toDB2Variable() + " = " +expr.toDB2String() + ";"
				return t
		else:
			if (this.flag_name == "XACT_ABORT" and this.isFlagOn() and this.getProc().hasExplicitTrans()):
				return ""
			else:
				return "\n" + TSQLParserTools.TabOut(tabcount, "-- UNIMPLEMENTED -> SET " + this.flag_name + " " + this.flag_on)

	#---------------------------------------------------------------------------
	def appendLineSeparator(this):
		return 0

###############################################################################

class SelectStatement(MultiRowStatement):
	#---------------------------------------------------------------------------
	def __init__(this, proc, distinct=0, limit_rows=None):
		MultiRowStatement.__init__(this, proc)
		this.distinct = distinct
		this.source_expr_list = None
		this.source_alias_list = None
		this.limit_rows = limit_rows
		this.plsql_cursor_name = None
		this.plsql_rs_num = None
		this.db2sql_cursor_name = None
		this.db2sql_rs_num = None
		this.db2_cursor = None 

	#---------------------------------------------------------------------------
	def setSourceExprList(this, expr_list):
		this.source_expr_list = expr_list

	#---------------------------------------------------------------------------
	def setSourceAliasList(this, alias_list):
		this.source_alias_list = alias_list

	#---------------------------------------------------------------------------
	def setAliasedSourceExprList(this, aliased_expr_list):
		expr_list = []
		alias_list = []
		for (expr,alias) in aliased_expr_list:
			expr_list.append(expr)
			alias_list.append(alias)
		this.setSourceExprList(expr_list)
		this.setSourceAliasList(alias_list)
	
	#---------------------------------------------------------------------------
	def setOrderByColumns(this, column_tuples):
		this.order_by_column_tuples = column_tuples

	#---------------------------------------------------------------------------
	def shouldLimitRowCount(this):
		return this.limit_rows

	#---------------------------------------------------------------------------
	def setPLSQLCursorName(this, name):
		this.plsql_cursor_name = name
		
	#---------------------------------------------------------------------------
	def getPLSQLCursorName(this):
		return this.plsql_cursor_name

	#---------------------------------------------------------------------------
	def setPLSQLResultSetNumber(this, rs_num):
		this.plsql_rs_num = rs_num
		this.setPLSQLCursorName("resultset"+str(rs_num))

	#---------------------------------------------------------------------------
	def setDB2SQLCursorName(this, name):
		this.db2sql_cursor_name = name
		
	#---------------------------------------------------------------------------
	def setDB2SQLResultSetNumber(this, rs_num):
		this.db2sql_rs_num = rs_num
		this.setDB2SQLCursorName("resultset"+str(rs_num))

	#---------------------------------------------------------------------------
	def getDB2SQLCursorName(this):
		return this.db2sql_cursor_name

	#---------------------------------------------------------------------------
	def setDB2Cursor(this, rs_num):
		this.setDB2SQLResultSetNumber(rs_num)
		this.db2_cursor = Cursor(this.getDB2SQLCursorName(),this.getProc())
		this.db2_cursor.setSelectStatement(this)
		this.db2_cursor.flagAsReturnToClient()
		this.db2_cursor.flagAsNotWithHold()

	#---------------------------------------------------------------------------
	def getTSQLSelectClauseHeader(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "SELECT")
		if (this.distinct == 1):
			t = t + " DISTINCT"
		if (this.limit_rows is not None):
			t = t + " TOP " + str(this.limit_rows)
		return t + "\n"

	#---------------------------------------------------------------------------
	def getTSQLSelectClause(this, tabcount):
		t = this.getTSQLSelectClauseHeader(tabcount)
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)
		for idx in range(0,count):
			expr = this.source_expr_list[idx]
			alias = this.source_alias_list[idx]
			t = t + tabs
			if (alias is not None):
				t = t + alias + " = "
			t = t + expr.toTSQLString(tabcount+1)
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getTSQLOrderByClause(this, tabcount):
		if (this.order_by_column_tuples is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "ORDER BY\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.order_by_column_tuples)
		for (col_expr,order) in this.order_by_column_tuples:
			t = t + tabs + col_expr.toTSQLString() + " " +order
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		t = this.getTSQLSelectClause(tabcount)
		t = t + this.getTSQLFromClause(tabcount)
		t = t + this.getTSQLWhereClause(tabcount)
		t = t + this.getTSQLGroupByClause(tabcount)
		t = t + this.getTSQLOrderByClause(tabcount)
		t = t + this.getTSQLHavingClause(tabcount)
		return t
		
	#---------------------------------------------------------------------------
	def getPLSQLSelectClauseHeader(this, tabcount):
		return_as_cursor = None
		if (this.plsql_cursor_name is not None):
			return_as_cursor = this.plsql_cursor_name
			
		if (return_as_cursor is not None):
			t = "\n" + TSQLParserTools.TabOut(tabcount, "OPEN "+return_as_cursor+" FOR SELECT")
		else:
			t = "\n" + TSQLParserTools.TabOut(tabcount, "SELECT")
		if (this.distinct == 1):
			t = t + " DISTINCT"
		return t + "\n"

	#---------------------------------------------------------------------------
	def getPLSQLSelectClause(this, tabcount):
		t = this.getPLSQLSelectClauseHeader(tabcount)
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)
		alias = None
		for idx in range(0,count):
			expr = this.source_expr_list[idx]
			if (this.source_alias_list is not None):
				alias = this.source_alias_list[idx]
			t = t + tabs
			t = t + expr.toPLSQLString(tabcount+1)
			if (alias is not None):
				t = t + " AS " + alias
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getPLSQLWhereClauseCondition(this, tabcount):
		orig_expr = MultiRowStatement.getPLSQLWhereClauseCondition(this, tabcount)
		if (this.limit_rows is None):
			return orig_expr
			
		if (orig_expr is not None):
			orig_expr = "(" + orig_expr + " AND ROWNUM <= " + str(this.limit_rows) + ")"
		else:
			orig_expr = "(ROWNUM <= " + str(this.limit_rows) + ")"
		return orig_expr

	#---------------------------------------------------------------------------
	def getPLSQLOrderByClause(this, tabcount):
		if (this.order_by_column_tuples is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "ORDER BY\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.order_by_column_tuples)
		for (col_expr,order) in this.order_by_column_tuples:
			t = t + tabs + col_expr.toPLSQLString() + " " +order
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def isAllColumnsQuery(this):
		if (this.source_expr_list is None):
			return 0
		
		if ((len(this.source_expr_list) == 1) and (this.source_expr_list[0].isLiteralValue("*"))):
			return 1
		return 0

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		t = this.getPLSQLSelectClause(tabcount)
		t = t + this.getPLSQLFromClause(tabcount)
		t = t + this.getPLSQLWhereClause(tabcount)
		t = t + this.getPLSQLGroupByClause(tabcount)
		t = t + this.getPLSQLOrderByClause(tabcount)
		t = t + this.getPLSQLHavingClause(tabcount)
		t = t + ";"
		return t
	
	#---------------------------------------------------------------------------
	def getDB2SelectClauseHeader(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "SELECT")
		if (this.distinct == 1):
			t = t + " DISTINCT"
		return t + "\n"

	#---------------------------------------------------------------------------
	def getDB2SelectClause(this, tabcount):
		t = this.getDB2SelectClauseHeader(tabcount)
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)
		for idx in range(0,count):
			expr = this.source_expr_list[idx]
			alias = this.source_alias_list[idx]
			t = t + tabs
			t = t + expr.toDB2String(tabcount+1)
			if (alias is not None):
				t = t + " AS " + alias
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getDB2OrderByClause(this, tabcount):
		if (this.order_by_column_tuples is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "ORDER BY\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.order_by_column_tuples)
		for (col_expr,order) in this.order_by_column_tuples:
			t = t + tabs + col_expr.toDB2String() + " " +order
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getDB2RowLimit(this, tabcount=1):
		if (this.limit_rows is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount, "FETCH FIRST "+ str(this.limit_rows))
		if( this.limit_rows == 1 ): 
			t = t+" ROW ONLY"
		else:
			t = t + " ROWS ONLY"

		return t
	#---------------------------------------------------------------------------
	def toDB2DeclarationString(this, tabcount=1):
 		t = this.getDB2SelectClause(tabcount)
 		t = t + this.getDB2FromClause(tabcount)
 		t = t + this.getDB2WhereClause(tabcount)
 		t = t + this.getDB2GroupByClause(tabcount)
 		t = t + this.getDB2HavingClause(tabcount)
		t = t + this.getDB2OrderByClause(tabcount) 
		t = t + this.getDB2RowLimit(tabcount)
		t = t + this.getDB2UpdateClause(tabcount)
		t = t + this.getDB2IsolationClause(tabcount)
		if (not this.shouldTargetUpgradeFramework() or not isinstance(this.getProc(), AnonymousBlock)):
			t = t + ";"
		return t
		
	#---------------------------------------------------------------------------
	def toDB2400DeclarationString(this, tabcount=1):
 		return this.toDB2DeclarationString(tabcount)

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return this.toDB2DeclarationString(tabcount)
	
	#---------------------------------------------------------------------------
	def toDB2CursorDeclarationString(this, tabcount=1):
		return this.db2_cursor.toDB2DeclarationString(tabcount)

	#---------------------------------------------------------------------------
	def toDB2OpenCursorString(this, tabcount=1):
		return this.db2_cursor.toDB2String(tabcount)

###############################################################################

class SelectIntoStatement(SelectStatement):
	#---------------------------------------------------------------------------
	def __init__(this, proc, distinct=0, limit_rows=None):
		SelectStatement.__init__(this, proc, distinct, limit_rows)
		this.target_variables = []
		
		# SELECT INTO statements with an UPDLOCK hint are rendered
		# as cursors on DB2 and Oracle. This is the cursor that they
		# are rendered as
		this.implicit_cursor = None

	#---------------------------------------------------------------------------
	def setAssignmentTargets(this, target_names):
		for var_name in target_names:
			variable = this.getProc().getVariableByName(var_name[1:])
			this.target_variables.append(variable)
			
	#---------------------------------------------------------------------------
	def getAssignmentTargets(this):
		return this.target_variables

	#---------------------------------------------------------------------------
	def setImplicitCursor(this, cursor):
		this.implicit_cursor = cursor

	#---------------------------------------------------------------------------
	def getImplicitCursor(this):
		return this.implicit_cursor

	#---------------------------------------------------------------------------
	def generatesRowCount(this):
		return False

	#---------------------------------------------------------------------------
	def getTSQLSelectClause(this, tabcount):
		t = this.getTSQLSelectClauseHeader(tabcount)
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)
		for idx in range(0,count):
			variable = this.target_variables[idx]
			expr = this.source_expr_list[idx]
			t = t + tabs + variable.toTSQLVariable() + " = " +expr.toTSQLString()
			if idx < count-1:
				t = t + "," + "\n"
		return t

	#---------------------------------------------------------------------------
	def getPLSQLFromClause(this, tabcount):
		if (this.getTableExpression() is not None):
			return SelectStatement.getPLSQLFromClause(this, tabcount)
		
		return "\n" + TSQLParserTools.TabOut(tabcount, "FROM DUAL")

	#---------------------------------------------------------------------------
	def getPLSQLSelectClause(this, tabcount):
		# Use the standard SELECT clause for the source column expression
		t = SelectStatement.getPLSQLSelectClause(this, tabcount)
		if (this.implicit_cursor is None):
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "INTO\n")
			tabs = TSQLParserTools.TabOut(tabcount+1)
			count = len(this.source_expr_list)
			for idx in range(0,count):
				variable = this.target_variables[idx]
				t = t + tabs + variable.toPLSQLVariable()
				if idx < count-1:
					t = t + "," + "\n"
		return t
		
	#---------------------------------------------------------------------------
	def isSingleAssignment(this):
		return (this.getTableExpression() is None) and (len(this.source_expr_list) == 1)

	#---------------------------------------------------------------------------
	# If this is a SELECT @var = @@ROWCOUNT then we need to
	# translate it into a straight variable assignment
	def checkForROWCOUNTSelect(this, tabcount=1):
		if (this.isSingleAssignment()):
			if (this.source_expr_list[0].isSpecialVariable("ROWCOUNT")):
				var = this.target_variables[0].toPLSQLVariable()
				return "\n" + TSQLParserTools.TabOut(tabcount, var+" := SQL%ROWCOUNT;")
			
		return None
	#---------------------------------------------------------------------------
	def getPLSQLSelectSet(this, tabcount):
		t = "\n"+ TSQLParserTools.TabOut(tabcount,"")
		count = len(this.source_expr_list)
		for idx in range(0,count):
			expr = this.source_expr_list[idx]
			variable = this.target_variables[idx]
			t = t + variable.toPLSQLVariable()  + " := " + expr.toPLSQLString()
			count = count - 1
			if count > 0:
				t = t + "," + "\n"
		return t
		
	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		t = this.checkForROWCOUNTSelect()
		if (t is not None):
			return t

		if (this.getTableExpression() is None):
			t = this.getPLSQLSelectSet(tabcount)
			t = t + ";"
			return t

		if (this.getTableExpression().requiresUpdateLock()):
			# We might need to handle NO_DATA_FOUND here
			t = ""

			state_var = this.getImplicitCursor().getName()+"_s"

			# Close the cursor if required			
			state_var = this.getImplicitCursor().getName()+"_s"
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "IF ("+state_var+" = 1) THEN")
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "	CLOSE "+this.getImplicitCursor().getName()+";")
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "	"+state_var+" := 0;")
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "END IF;")

			# Open the cursor
			select_str = SelectStatement.toPLSQLString(this, tabcount+1)
			open_str = this.getImplicitCursor().getPLSQLDeclaration(tabcount) + " FOR"
			open_str = open_str + select_str[0:-1] + " FOR UPDATE;"
			t = t + TSQLParserTools.TabOut(tabcount, open_str)
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, state_var+" := 1;")
			
			# Fetch the columns from the cursor
			fetch_stmt = FetchStatement(this.getCurrentBlock(), this.getImplicitCursor(), True)
			fetch_stmt.setTargetVariables(this.getAssignmentTargets())
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, fetch_stmt.toPLSQLString(tabcount))
			return t

		select_str = SelectStatement.toPLSQLString(this)
		if (this.isSingleAssignment()):
			select_lines = string.split(select_str, "\n")
			select_str = TSQLParserTools.Crunch(select_lines)
		
		
		#if (s[0] == " "):
		#	s = s[1:]

		#
		# Oracle raises a PL/SQL NO_DATA_FOUND exception if a SELECT INTO statement
		# results in no rows. We trap this and assign NULL to the variables involved
		# (well, actually we assume they were initialized to NULL which is true
		# unless they've been changed).
		#
		t = "\n" + TSQLParserTools.TabOut(tabcount, "BEGIN")
		t = t + "\n" + TSQLParserTools.TabOut(tabcount+1, select_str)
		t = t + "\n" + TSQLParserTools.TabOut(tabcount, "EXCEPTION")
		t = t + "\n" + TSQLParserTools.TabOut(tabcount+1, "WHEN NO_DATA_FOUND THEN NULL;")
		t = t + "\n" + TSQLParserTools.TabOut(tabcount, "END;")
		
		return t

	#---------------------------------------------------------------------------
	def getDB2SelectSet(this, tabcount):
		t = "\n"
		count = len(this.source_expr_list)
		for idx in range(0,count):
			t = t + TSQLParserTools.TabOut(tabcount,"SET ")
			expr = this.source_expr_list[idx]
			variable = this.target_variables[idx]
			t = t + variable.toDB2Variable()  + " = " + expr.toDB2String()
			count = count - 1
			if count > 0:
				t = t + ";" + "\n"
		return t

	#---------------------------------------------------------------------------
	# SELECT <expressions> INTO <variables>
	def getDB2SelectClause(this, tabcount):
		t = this.getDB2SelectClauseHeader(tabcount)
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)

		# first we get all the expressions
		for idx in range(0,count):
			expr = this.source_expr_list[idx]
			t = t + tabs + expr.toDB2String()
			if idx < count-1:
				t = t + "," + "\n"
		if (this.implicit_cursor is None):
			t = t + "\n" + TSQLParserTools.TabOut(tabcount) + "INTO\n"
		
			#then we get all the variables
			for idx in range(0,count):
				variable = this.target_variables[idx]
				t = t + tabs + variable.toDB2Variable()
				if idx < count-1:
					t = t + "," + "\n"

		return t
	#---------------------------------------------------------------------------
	def getDB2SelectIntoOneVariable(this, tabcount=1):
		t = "\n" + TSQLParserTools.TabOut(tabcount,"SET ")
		t = t + this.target_variables[0].toDB2Variable() + " = (" 
 		t = t + "\n" + TSQLParserTools.TabOut(tabcount+1,"SELECT ") 
		t = t + "\n" + TSQLParserTools.TabOut(tabcount+2,"")
		t = t + this.source_expr_list[0].toDB2String()
		t = t + this.getDB2FromClause(tabcount+1)
 		t = t + this.getDB2WhereClause(tabcount+1)
 		t = t + this.getDB2GroupByClause(tabcount+1)
 		t = t + this.getDB2HavingClause(tabcount+1)
 		t = t + this.getDB2OrderByClause(tabcount+1) 
 		t = t + this.getDB2RowLimit(tabcount+1)
 		t = t + this.getDB2UpdateClause(tabcount+1)
 		t = t + this.getDB2IsolationClause(tabcount+1)
		t = t + "\n" + TSQLParserTools.TabOut(tabcount,");")
		return t 

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		#if there is not FROM clause then for DB2 it is a SET statement
		if (this.getTableExpression() is None):
			t = this.getDB2SelectSet(tabcount)
			t = t + ";"
			return t
			
		if (this.getTableExpression().requiresUpdateLock()):
			t = ""
			
			# Close the cursor if required			
			state_var = this.getImplicitCursor().getName()+"_s"
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "IF ("+state_var+" = 1) THEN")
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "	CLOSE "+this.getImplicitCursor().getName()+";")
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "	SET "+state_var+" = 0;")
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "END IF;")

			# Open the cursor
			state_var = this.getImplicitCursor().getName()+"_s"
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "OPEN "+this.getImplicitCursor().getName()+";")
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "SET "+state_var+" = 1;")
			
			# Fetch the columns from the cursor
			fetch_stmt = FetchStatement(this.getCurrentBlock(), this.getImplicitCursor(), True)
			fetch_stmt.setTargetVariables(this.getAssignmentTargets())
			t = t + TSQLParserTools.TabOut(tabcount, fetch_stmt.toDB2String(tabcount))
			return t

		# Select intos are treated differently for Functions and Anonymous Blocks 
		if( isinstance(this.getProc(), AnonymousBlock) or isinstance(this.getProc(), Function) ): 
			# if there is just one target variable then it is a special case
			if( len(this.target_variables) == 1 ):
				t = this.getDB2SelectIntoOneVariable(tabcount)	
			else:
				t = "DB2 does not support SELECT ... INTO for multiple variables in Functions and Anonymous Blocks - "
				t = t + "\nThis is the offending TSQL input:\n"
				t = t + this.toTSQLString()
				raise InsufficientInfo(t)
			return t

		t = this.getDB2SelectClause(tabcount)
		t = t + this.getDB2FromClause(tabcount)
		t = t + this.getDB2WhereClause(tabcount)
		t = t + this.getDB2GroupByClause(tabcount)
		t = t + this.getDB2HavingClause(tabcount)
		t = t + this.getDB2OrderByClause(tabcount) 
		t = t + this.getDB2RowLimit(tabcount)
		t = t + this.getDB2UpdateClause(tabcount)
		t = t + this.getDB2IsolationClause(tabcount)
		t = t + ";" 
		return t

	#---------------------------------------------------------------------------
	def appendLineSeparator(this):
		if (this.isSingleAssignment()):
			return 0
		return SelectStatement.appendLineSeparator(this)

###############################################################################

class UnionStatement(SelectStatement):
	#---------------------------------------------------------------------------
	def __init__(this, proc):
		SelectStatement.__init__(this, proc)
		this.select_statements = []
		this.all_rows = []

	#---------------------------------------------------------------------------
	def addInitialSelectStatement(this, stmt):
		this.select_statements.append(stmt)

	#---------------------------------------------------------------------------
	def addSelectStatement(this, stmt, all_rows):
		this.select_statements.append(stmt)
		this.all_rows.append(all_rows)

	#---------------------------------------------------------------------------
	def removeLastSelectOrderByClause(this):
		last_index = len(this.select_statements)-1

		if (this.select_statements[last_index].hasOrderByClause()):
			last_select_statement = copy.copy(this.select_statements[last_index])
			this.select_statements[last_index].order_by_column_tuples = None
			return last_select_statement.getTSQLOrderByClause(1)
		else:
			return None

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		count = len(this.select_statements)-1
		s = ""
		all_rows_idx = 0
		for stmt in this.select_statements:
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "(")
			s = s + "\n" + stmt.toTSQLString(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, ")")
			if (count > 0):
				union = "UNION"
				if (this.all_rows[all_rows_idx]):
					union = union + " ALL"
				s = s + "\n" + TSQLParserTools.TabOut(tabcount, union)
			count = count - 1
			all_rows_idx = all_rows_idx + 1
	
		s = s + this.getTSQLOrderByClause(tabcount)
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = ""
		if (this.plsql_cursor_name is not None):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "OPEN "+this.plsql_cursor_name+" FOR")

		count = len(this.select_statements)-1
		all_rows_idx = 0
		for stmt in this.select_statements:
			s = s + "\n" + stmt.toPLSQLString(tabcount+1)[0:-1]	# Chop off the ';'
			if (count > 0):
				union = "UNION"
				if (this.all_rows[all_rows_idx]):
					union = union + " ALL"
				s = s + "\n" + TSQLParserTools.TabOut(tabcount, union)
			count = count - 1
			all_rows_idx = all_rows_idx + 1
		
		s = s + this.getPLSQLOrderByClause(tabcount)
		s = s + ";"
		return s

	#---------------------------------------------------------------------------
	# Called when this is rendered as a cursor upfront for DB2
	def toDB2DeclarationString(this, tabcount=1):
		count = len(this.select_statements)-1
		s = ""
		all_rows_idx = 0
		for stmt in this.select_statements:
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, "(")
			select_stmt = stmt.toDB2String(tabcount+1)
			# chop off the ; if its the last char
			if (select_stmt[len(select_stmt)-1] == ';'):
				select_stmt = select_stmt[0:-1]
			s = s + "\n" + select_stmt
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, ")")
			if (count > 0):
				union = "UNION"
				if (this.all_rows[all_rows_idx]):
					union = union + " ALL"
				s = s + "\n" + TSQLParserTools.TabOut(tabcount, union)
			count = count - 1
			all_rows_idx = all_rows_idx + 1
		
		s = s + this.getDB2OrderByClause(tabcount)
		s = s + ";"
		return s

	#---------------------------------------------------------------------------
	# Called when this is rendered as a cursor upfront for DB2
	def toDB2400DeclarationString(this, tabcount=1):
		return this.toDB2DeclarationString(tabcount)

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
 		return this.toDB2DeclarationString(tabcount)

###############################################################################

class DeleteStatement(MultiRowStatement):
	#---------------------------------------------------------------------------
	def __init__(this, proc):
		MultiRowStatement.__init__(this, proc)
		this.limit_rows = None

	#---------------------------------------------------------------------------
	def resolveIfDeleteUsingCursor(this):
		cond = this.getWhereConditional()
		if (cond is None):
			return
		cursor = cond.isCurrentOfTest()
		if (cursor is None):
			return
		
		#
		# Cursors referenced by CURRENT OF in a DELETE must be declared statically
		# (as locals) and marked as FOR UPDATE.
		#
		cursor.flagAsLocalCursor()

	#---------------------------------------------------------------------------
	def shouldLimitRowCount(this):
		return this.limit_rows

	#---------------------------------------------------------------------------
	def setLimitRowCount(this, limit_rows):
		this.limit_rows = limit_rows

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		t = ""
		t = t + "\n" + TSQLParserTools.TabOut(tabcount, "DELETE")
		if this.shouldLimitRowCount():
			t = t + " TOP (" + str(this.limit_rows) + ") "
		t = t + this.getTSQLFromClause(tabcount)
		t = t + this.getTSQLWhereClause(tabcount)		
		return t

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "DELETE")
		if this.shouldLimitRowCount():
			t = t + "\n" + "DELETE TOP UNIMPLEMENTED"	
		t = t + this.getPLSQLFromClause(tabcount)
		t = t + this.getPLSQLWhereClause(tabcount)
		if (not this.shouldTargetUpgradeFramework() or not isinstance(this.getProc(), AnonymousBlock)):
			t = t + ";"
		return t

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "DELETE")
		if this.shouldLimitRowCount():
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "FROM")
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "( SELECT * ")
			tabcount = tabcount + 1
		t = t + this.getDB2FromClause(tabcount)
		t = t + this.getDB2WhereClause(tabcount)
		if this.shouldLimitRowCount():
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, "FETCH FIRST " + str(this.limit_rows) + " ROWS ONLY ")
		if this.shouldLimitRowCount():
			tabcount = tabcount - 1
			t = t + "\n" + TSQLParserTools.TabOut(tabcount, ")")
		t = t + this.getDB2IsolationClause(tabcount)
		if (not this.shouldTargetUpgradeFramework() or not isinstance(this.getProc(), AnonymousBlock)):
			t = t + ";"
		return t

###############################################################################

class UpdateStatement(MultiRowStatement):
	#---------------------------------------------------------------------------
	def __init__(this, proc):
		MultiRowStatement.__init__(this, proc)
		this.column_names = []

	#---------------------------------------------------------------------------
	def resolveIfUpdateUsingCursor(this):
		cond = this.getWhereConditional()
		if (cond is None):
			return
		cursor = cond.isCurrentOfTest()
		if (cursor is None):
			return
		
		#
		# Cursors referenced by CURRENT OF in a UPDATE must be declared statically
		# (as locals) and marked as FOR UPDATE.
		#
		cursor.flagAsLocalCursor()

	#---------------------------------------------------------------------------
	def setAssignmentTargets(this, column_names):
		this.column_names = column_names

	#---------------------------------------------------------------------------
	def getTSQLUpdateClause(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "UPDATE\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.getTableExpression().toTSQLString())
		return t

	#---------------------------------------------------------------------------
	def getTSQLSetClause(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "SET\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)
		for idx in range(0,count):
			col_name = this.column_names[idx]
			expr = this.source_expr_list[idx]
			t = t + tabs + col_name + " = "  + expr.toTSQLString()
			if idx < count-1:
				t = t + ",\n"
		return t

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		t = this.getTSQLUpdateClause(tabcount)
		t = t + this.getTSQLSetClause(tabcount)
		t = t + this.getTSQLWhereClause(tabcount)
		t = t + "\n"
		return t

	#---------------------------------------------------------------------------
	def getPLSQLUpdateClause(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "UPDATE\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.getTableExpression().toPLSQLString())
		return t

	#---------------------------------------------------------------------------
	def getPLSQLSetClause(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "SET\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)
		for idx in range(0,count):
			col_name = this.column_names[idx]
			expr = this.source_expr_list[idx]
			expr_str = expr.toPLSQLString()
			if (expr.isSelectStatement()):
				expr_str = "(" + expr_str + ")"
			t = t + tabs + col_name + " = " + expr_str
			if idx < count-1:
				t = t + ",\n"
		return t

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		t = this.getPLSQLUpdateClause(tabcount)
		t = t + this.getPLSQLSetClause(tabcount)
		t = t + this.getPLSQLWhereClause(tabcount)
		if (not this.shouldTargetUpgradeFramework() or not isinstance(this.getProc(), AnonymousBlock)):
			t = t + ";"
		return t

	#---------------------------------------------------------------------------
	def getDB2UpdateClause(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "UPDATE\n")
		t = t + TSQLParserTools.TabOut(tabcount+1, this.getTableExpression().toDB2String())
		return t

	#---------------------------------------------------------------------------
	def getDB2SetClause(this, tabcount):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "SET\n")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.source_expr_list)
		for idx in range(0,count):
			col_name = this.column_names[idx]
			expr = this.source_expr_list[idx]
			expr_str = expr.toDB2String()
			if (expr.isSelectStatement()):
				expr_str = "(" + expr_str + ")"
			t = t + tabs + col_name + " = " + expr_str
			if idx < count-1:
				t = t + ",\n"
		return t

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		t = this.getDB2UpdateClause(tabcount)
		t = t + this.getDB2SetClause(tabcount)
		t = t + this.getDB2WhereClause(tabcount)
		t = t + this.getDB2IsolationClause(tabcount)
		if (not this.shouldTargetUpgradeFramework() or not isinstance(this.getProc(), AnonymousBlock)):
			t = t + ";"
		t = t + "\n"
		return t

###############################################################################

class InsertStatement(MultiRowStatement):
	#---------------------------------------------------------------------------
	def __init__(this, proc):
		MultiRowStatement.__init__(this, proc)
		this.column_names = None
		this.values = None
		this.select_stmt = None

	#---------------------------------------------------------------------------
	def setColumnNames(this, column_names):
		this.column_names = column_names

	#---------------------------------------------------------------------------
	def setSelectStatement(this, stmt):
		this.select_stmt = stmt

	#---------------------------------------------------------------------------
	def getSelectStatement(this):
		return this.select_stmt
		
	#---------------------------------------------------------------------------
	def hasSelectStatement(this):
		return (this.select_stmt is not None)

	#---------------------------------------------------------------------------
	def generatesRowCount(this):
		return True

	#---------------------------------------------------------------------------
	def setValues(this, expr_list):
		this.values = expr_list

	#---------------------------------------------------------------------------
	def getColumnListClause(this, tabcount):
		if (this.column_names is None):
			return ""
		t = "\n" + TSQLParserTools.TabOut(tabcount+1, "(")
		tabs = TSQLParserTools.TabOut(tabcount+1)
		count = len(this.column_names)
		for col_name in this.column_names:
			t = t + "\n" + tabs + col_name
			count = count - 1
			if count > 0:
				t = t + "," 
		t = t + "\n" + TSQLParserTools.TabOut(tabcount+1, ")")
		return t

	#---------------------------------------------------------------------------
	def getTSQLInsertClause(this, tabcount):
		t = TSQLParserTools.TabOut(tabcount, "INSERT INTO")
		t = t + "\n" + TSQLParserTools.TabOut(tabcount+1, this.getTableExpression().toTSQLString())
		return t

	#---------------------------------------------------------------------------
	def getTSQLSelectClause(this, tabcount):
		return this.select_stmt.toTSQLString(tabcount-1)

	#---------------------------------------------------------------------------
	def getTSQLValuesClause(this, tabcount):
		return "\n" + TSQLParserTools.TabOut(tabcount, "VALUES "+this.values.toTSQLString(tabcount)+"")

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		t = this.getTSQLInsertClause(tabcount)
		t = t + this.getColumnListClause(tabcount)
		if (this.select_stmt is not None):
			t = t + this.getTSQLSelectClause(tabcount+1)
		else:
			t = t + this.getTSQLValuesClause(tabcount)
		return "\n" + t

	#---------------------------------------------------------------------------
	def getPLSQLInsertClause(this, tabcount):
		t = TSQLParserTools.TabOut(tabcount, "INSERT INTO")
		t = t + "\n" + TSQLParserTools.TabOut(tabcount+1, this.getTableExpression().toPLSQLString())
		return t

	#---------------------------------------------------------------------------
	def getPLSQLSelectClause(this, tabcount):
		return this.select_stmt.toPLSQLString(tabcount-1)[0:-1]	# Trim off ';'

	#---------------------------------------------------------------------------
	def getPLSQLValuesClause(this, tabcount):
		return "\n" + TSQLParserTools.TabOut(tabcount, "VALUES "+this.values.toPLSQLString(tabcount)+"")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=0):
		t = this.getPLSQLInsertClause(tabcount)
		t = t + this.getColumnListClause(tabcount)
		if (this.select_stmt is not None):
			t = t + this.getPLSQLSelectClause(tabcount+1)
		else:
			t = t + this.getPLSQLValuesClause(tabcount)
		if (not this.shouldTargetUpgradeFramework() or not isinstance(this.getProc(), AnonymousBlock)):
			t = t + ";"
		return "\n" + t

	#---------------------------------------------------------------------------
	def getDB2InsertClause(this, tabcount):
		t = TSQLParserTools.TabOut(tabcount, "INSERT INTO")
		t = t + "\n" + TSQLParserTools.TabOut(tabcount+1, this.getTableExpression().toDB2String())
		return t

	#---------------------------------------------------------------------------
	def getDB2SelectClause(this, tabcount):
		return this.select_stmt.toDB2String(tabcount-1)

	#---------------------------------------------------------------------------
	def getDB2ValuesClause(this, tabcount):
		return "\n" + TSQLParserTools.TabOut(tabcount, "VALUES "+this.values.toDB2String(tabcount)+"")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		t = this.getDB2InsertClause(tabcount)
		t = t + this.getColumnListClause(tabcount)
		if (this.select_stmt is not None):
			t = t + this.getDB2SelectClause(tabcount+1)
		else:
			t = t + this.getDB2ValuesClause(tabcount)
			t = t + this.getDB2IsolationClause(tabcount)
			if (not this.shouldTargetUpgradeFramework() or not isinstance(this.getProc(), AnonymousBlock)):
				t = t + ";"
		return "\n" + t

###############################################################################

class Cursor(SQLObject):

	CURSOR_ATTRIBS = \
		[
			"LOCAL",
			"GLOBAL",
			"INSENSITIVE",
			"READ ONLY",
			"TSQL_SCROLL",
			"SQL92_SCROLL",
			"FAST_FORWARD",
			"FORWARD_ONLY",
			"READ_ONLY",
			"STATIC",
			"DYNAMIC",
			"KEYSET",
			"UPDATE"
		]

	#---------------------------------------------------------------------------
	def __init__(this, name, block):
		SQLObject.__init__(this)
		this.name = name
		this.block = block
		this.attribs = {}
		this.local_scope = 0
		this.global_scope = 0
		this.insensitive = 0
		this.scroll = 0
		this.fast_forward = 0
		this.forward_only = 0
		this.static = 0
		this.dynamic = 0
		this.keyset = 0
		this.select_statement = None
		this.readonly = 0
		this.update = 0
		this.update_column_names = None
		
		this.is_local_cursor = 0
		this.is_return_to_client = 0
		this.is_with_hold = 1

	#---------------------------------------------------------------------------
	def getName(this):
		return this.name

	#---------------------------------------------------------------------------
	def setAttrib(this, attrib, on):
		if (attrib not in Cursor.CURSOR_ATTRIBS):
			raise InvalidCursorAttrib("Invalid cursor attribute: "+attrib)
		this.attribs[attrib] = 1

	#---------------------------------------------------------------------------
	def setSelectStatement(this, stmt):
		this.select_statement = stmt
	
	#---------------------------------------------------------------------------
	def isLocal(this):
		return this.attribs.has_key("LOCAL")

	#---------------------------------------------------------------------------
	def isGlobal(this):
		return this.attribs.has_key("GLOBAL")

	#---------------------------------------------------------------------------
	def isInsensitive(this):
		return this.attribs.has_key("INSENSITIVE")

	#---------------------------------------------------------------------------
	def isSQL92Scroll(this):
		return this.attribs.has_key("SQL92_SCROLL")

	#---------------------------------------------------------------------------
	def isTSQLScroll(this):
		return this.attribs.has_key("TSQL_SCROLL")

	#---------------------------------------------------------------------------
	def isScroll(this):
		return this.isSQL92Scroll() or this.isTSQLScroll()

	#---------------------------------------------------------------------------
	def isFastForward(this):
		return this.attribs.has_key("FAST_FORWARD")

	#---------------------------------------------------------------------------
	def isForwardOnly(this):
		return this.attribs.has_key("FORWARD_ONLY")

	#---------------------------------------------------------------------------
	def isStatic(this):
		return this.attribs.has_key("STATIC")

	#---------------------------------------------------------------------------
	def isDynamic(this):
		return this.attribs.has_key("DYNAMIC")

	#---------------------------------------------------------------------------
	def isKeySet(this):
		return this.attribs.has_key("KEYSET")

	#---------------------------------------------------------------------------
	def isSQL92ReadOnly(this):
		return this.attribs.has_key("READ ONLY")

	#---------------------------------------------------------------------------
	def isTSQLReadOnly(this):
		return this.attribs.has_key("READ_ONLY")

	#---------------------------------------------------------------------------
	def isReadOnly(this):
		return this.isSQL92ReadOnly() or this.isTSQLReadOnly()

	#---------------------------------------------------------------------------
	def isUpdate(this):
		return this.attribs.has_key("UPDATE")

	#---------------------------------------------------------------------------
	def setUpdateColumns(this, col_list):
		this.update_column_names = col_list
		this.setAttrib("UPDATE", 1)

	#---------------------------------------------------------------------------
	def flagAsLocalCursor(this):
		this.is_local_cursor = 1
	
	#---------------------------------------------------------------------------
	def isLocalCursor(this):
		return this.is_local_cursor

	#---------------------------------------------------------------------------
	def flagAsReturnToClient(this):
		this.is_return_to_client = 1

	#---------------------------------------------------------------------------
	def isReturnToClient(this):
		return this.is_return_to_client

	#---------------------------------------------------------------------------
	def flagAsNotWithHold(this):
		this.is_with_hold = 0

	#---------------------------------------------------------------------------
	def isWithHold(this):
		return this.is_with_hold

	#---------------------------------------------------------------------------
	def getTSQLDeclaration(this, tabcount):
		s = TSQLParserTools.TabOut(tabcount, "DECLARE " + this.name)
		if (this.isInsensitive() == 1):
			s = s + " INSENSITIVE"
		if (this.isSQL92Scroll() == 1):
			s = s + " SCROLL"
		s = s + " CURSOR"
		return s

	#---------------------------------------------------------------------------
	def getTSQLSelectStatement(this, tabcount):
		return " FOR" + this.select_statement.toTSQLString(tabcount)

	#---------------------------------------------------------------------------
	def getTSQLCursorModifiers(this, tabcount):
		mods = []

		if( this.isLocal() == 1 ):
			mods.append("LOCAL")
		elif( this.isGlobal() == 1 ):
			mods.append("GLOBAL")

		if (this.isForwardOnly() == 1):
			mods.append("FORWARD_ONLY")
		elif (this.isTSQLScroll() == 1):
			mods.append("SCROLL")

		if (this.isStatic() == 1):
			mods.append("STATIC")
		elif (this.isDynamic() == 1):
			mods.append("DYNAMIC")
		elif (this.isKeySet() == 1):
			mods.append("KEYSET")
		elif (this.isFastForward() == 1):
			mods.append("FAST_FORWARD")

		if (this.isTSQLReadOnly() == 1):
			mods.append("READ_ONLY")
		
		s = ""
		if (len(mods) > 0):
			s = " " + string.join(mods, " ")
		
		return s

	#---------------------------------------------------------------------------
	def getTSQLSelectModifiers(this, tabcount):
		s = ""
		tabs = TSQLParserTools.TabOut(tabcount+1)
		if (this.isSQL92ReadOnly() == 1):
			s = s + tabs + "FOR READ ONLY"
		elif (this.isUpdate() == 1):
			s = s + tabs + "FOR UPDATE"
			if (this.update_column_names is not None):
				s = s + " OF " + string.join(this.update_column_names, ", ")
		return s

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "\n" + this.getTSQLDeclaration(tabcount)
		s = s + this.getTSQLCursorModifiers(tabcount+1)
		s = s + this.getTSQLSelectStatement(tabcount+1)
		s = s + this.getTSQLSelectModifiers(tabcount+1)
		return s

	#---------------------------------------------------------------------------
	def getPLSQLDeclaration(this, tabcount):
		return "\n" + TSQLParserTools.TabOut(tabcount, "OPEN " + this.name)

	#---------------------------------------------------------------------------
	def getPLSQLSelectStatement(this, tabcount):
		s = this.select_statement.toPLSQLString(tabcount+1)
		if (this.is_local_cursor == 1):
			s = s[0:-1] + "\n" + TSQLParserTools.TabOut(tabcount+1, "FOR UPDATE;")
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = this.getPLSQLDeclaration(tabcount)
		if (this.is_local_cursor == 0):
			s = s + " FOR" + this.getPLSQLSelectStatement(tabcount)
		else:
			s = s + ";"
		return s

	#---------------------------------------------------------------------------
	def getDB2CursorModifiers(this, tabcount):
		s = ""
		
		# Prevents the cursor from being closed as a consequence of a commit operation.
		if (this.isWithHold()):
			s = s + " WITH HOLD"
			
		# for cursors that are for update/delete (local update cursors)  we do not 
	   # specify WITH RETURN TO CALLER
		if( this.is_local_cursor != 1 ):
			if( this.isReturnToClient()):
				s = s + " WITH RETURN TO CLIENT"	
			else:
				s = s + " WITH RETURN TO CALLER"

		return s
		
	#---------------------------------------------------------------------------
	def getDB2400CursorModifiers(this, tabcount):
		s = ""
		
		# Prevents the cursor from being closed as a consequence of a commit operation.
		s = s + " WITH HOLD"
			
		# for cursors that are for update/delete (local update cursors) we do not 
	   # specify WITH RETURN
		if( this.is_local_cursor != 1 ):	
			s = s + " WITH RETURN"
	
		return s

	#---------------------------------------------------------------------------
	def usesOutOfScopeTempTable(this):
		table = this.select_statement.getTableExpression()
		if( table is None):
			return False
		return not this.block.getProc().isTempTableCreated(table.getName())

	#---------------------------------------------------------------------------
	def requiresDynamicSql(this):
		return False

	#---------------------------------------------------------------------------
	def getDB2SelectStatement(this, tabcount):
		if this.requiresDynamicSql():
			#This cursor requires dynamic sql
			#In order for the stored procedure to compile we need to use a PREPARED statement.
			s = " FOR\n"
			s = s + TSQLParserTools.TabOut(tabcount+1, this.getPrepStmtName() + ";")
		else:
			s = " FOR" + this.select_statement.toDB2DeclarationString(tabcount+1)

		if (this.is_local_cursor == 1):
			s = s[0:-1] + "\n" + TSQLParserTools.TabOut(tabcount+1, "FOR UPDATE;")

		return s

	#---------------------------------------------------------------------------
	def getDB2DeclarationHeader(this, tabcount):
		s = ""
		if this.requiresDynamicSql():
			#This cursor requires dynamic sql
			#In order for the stored procedure to compile we need to use a PREPARED statement.
			s = TSQLParserTools.TabOut(tabcount, "DECLARE " + this.getPrepStmtStringvarName() + " VARCHAR(4000);") + "\n"
			
		s = s + TSQLParserTools.TabOut(tabcount, "DECLARE " + this.name + " CURSOR")
		return s

	#---------------------------------------------------------------------------
	def toDB2DeclarationString(this, tabcount=1):
		s = this.getDB2DeclarationHeader(tabcount)
		s = s + this.getDB2CursorModifiers(tabcount)
		s = s + this.getDB2SelectStatement(tabcount)
		return s

	#---------------------------------------------------------------------------
	def toDB2400DeclarationString(this, tabcount=1):
		s = this.getDB2DeclarationHeader(tabcount)
		s = s + this.getDB2400CursorModifiers(tabcount)
		s = s + this.getDB2SelectStatement(tabcount)
		return s
	
	#---------------------------------------------------------------------------
	#Used for when the cursor accesses a temp table and needs to use a prepared statement.
	def getPrepStmtStringvarName(this):
		return "v_" + this.name + "_ststr";
		
	#---------------------------------------------------------------------------
	#Used for when the cursor accesses a temp table and needs to use a prepared statement.	
	def getPrepStmtName(this):
		return "v_" + this.name + "_stmt";
		
	#---------------------------------------------------------------------------
	def toDB2String(this,tabcount=1):
		s = ""
		if this.requiresDynamicSql():
			#This cursor requires dynamic sql
			#In order for the stored procedure to compile we need to use a PREPARED statement.
			s = TSQLParserTools.TabOut(tabcount, "PREPARE " + this.getPrepStmtName() + " FROM " + this.getPrepStmtStringvarName() + ";") + "\n"
			
		s = s + TSQLParserTools.TabOut(tabcount, "OPEN " + this.name + ";")
		return s;

###############################################################################

class ExecProcParameter(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, name, expr, output, default):
		SQLObject.__init__(this)
		this.name_var = None
		if (name is not None):
			# Type is unimportant, this is a hack to render the name properly
			this.name_var = Variable(name[1:], "INT")
		this.expr = expr
		this.output = output
		this.default = default

		if (this.expr.isVariable() and (this.output == 1)):
			this.expr.getRoot().getVariable().setIsUsedAsOutputParameter()

	#---------------------------------------------------------------------------
	def getExpr(this):
		return this.expr

	#---------------------------------------------------------------------------
	def isOutputParam(this):
		return this.output

	#---------------------------------------------------------------------------
	def isInputParam(this):
		return (this.output is None) 

	#---------------------------------------------------------------------------
	def isDefaultParam(this):
		return this.default

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		t = ""
		if (this.name_var is not None):
			t = t + this.name_var.toTSQLVariable() + " = "
		t = t + this.expr.toTSQLString()
		if (this.output is not None):
			t = t + " OUTPUT"
		if (this.default is not None):
			t = t + " DEFAULT"
		return t

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		t = ""
		if (this.name_var is not None):
			t = t + this.name_var.toPLSQLVariable() + " => "
		t = t + this.expr.toPLSQLString()
		if (this.default is not None):
			t = t + " DEFAULT"
		return t

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		t = ""
		if (this.name_var is not None):
			t = t + this.name_var.toDB2Variable() + "="
	
		t = t+ this.expr.toDB2String() 
		if (this.default is not None):
			t = t + " DEFAULT"
		return t

###############################################################################

class ExecResultSet:
	#---------------------------------------------------------------------------
	def __init__(this, block):
		this.block = block
		this.plsql_cursor_name = None
		this.plsql_rs_num = None
		this.db2sql_cursor_name = None
		this.db2sql_rs_num = None

	#---------------------------------------------------------------------------
	def setPLSQLCursorName(this, name):
		this.plsql_cursor_name = name
		
	#---------------------------------------------------------------------------
	def setPLSQLResultSetNumber(this, rs_num):
		this.plsql_rs_num = rs_num
		this.setPLSQLCursorName("resultset"+str(rs_num))

	#---------------------------------------------------------------------------
	def getPLSQLCursorName(this):
		return this.plsql_cursor_name

	#---------------------------------------------------------------------------
	def setDB2SQLCursorName(this, name):
		this.db2sql_cursor_name = name
		
	#---------------------------------------------------------------------------
	def setDB2SQLResultSetNumber(this, rs_num):
		this.db2sql_rs_num = rs_num
		this.setDB2SQLCursorName("resultset"+str(rs_num))

	#---------------------------------------------------------------------------
	def getDB2SQLCursorName(this):
		return this.db2sql_cursor_name

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return this.getPLSQLCursorName()

	#---------------------------------------------------------------------------
	# for db2 we dont render anything
	def toDB2DeclarationString(this,tabcount=1):
		return ""

	#---------------------------------------------------------------------------
	# for db2 we dont render anything
	def toDB2400DeclarationString(this,tabcount=1):
		return ""

###############################################################################

class ExecProcStatement(SQLObjectWithID):
	#---------------------------------------------------------------------------
	def __init__(this, proc_name, ret_var_name, block):
		SQLObjectWithID.__init__(this)
		this.proc_name = proc_name
		if (ret_var_name is not None):
			this.return_variable = block.getVariableByName(ret_var_name[1:])
		else:
			this.return_variable = None

		this.block = block
		this.params = []
		this.rs_list = []
		
		this.render_standalone = 0

		# Check if the stored procedure 	call is recursive
		if( str(proc_name) == str(block.getProcName())):
			this.is_recursive_call = True
			proc = block.getProc()
			proc.setHasExecImmediate()
		else:
			this.is_recursive_call = False
		
	#---------------------------------------------------------------------------
	def setParameters(this, params):
		this.params = params

	#---------------------------------------------------------------------------
	def getParameters(this):
		return this.params

	#---------------------------------------------------------------------------
	def setRenderStandalone(this):
		this.render_standalone = 1

	#---------------------------------------------------------------------------
	def addResultSets(this, rs_count):
		for i in range(rs_count):
			exec_rs = ExecResultSet(this.block)
			exec_rs.setPLSQLResultSetNumber(i)
			this.rs_list.append(exec_rs)

	#---------------------------------------------------------------------------
	def getTargetProcName(this):
		if (this.proc_name.getSchema() is not None):
			# Currently we do not support inter-schema dependency resolution
			return None
		return this.proc_name.getObject()

	#---------------------------------------------------------------------------
	def getResultSetCount(this):
		return len(this.rs_list)

	#---------------------------------------------------------------------------
	def getResultSets(this):
		return this.rs_list

	#---------------------------------------------------------------------------
	def renderAsJDBCCall(this):
		if (this.shouldTargetUpgradeFramework() and isinstance(this.block, AnonymousBlock)):
			return True
		return False

	#---------------------------------------------------------------------------
	def renderAsDB2PreparedStatement(this, tabcount, proc_name_str):
		markup_str = "("
		param_str = ""
		exec_str = "EXECUTE vg_prepared_stmt"
		params = this.getParameters()
	
		if(len(params) > 0):
			in_params = []
			out_params = []
		
			# collect IN and OUTPUT params and	
			# construct parameter marker string
			for param in params:
				if param.isOutputParam():
					out_params.append(param)
					in_params.append(param)
				if param.isInputParam():
					in_params.append(param)
				markup_str = markup_str + '?,'

			markup_str = markup_str[:-1] #remove trailing ,

			# deal with OUTPUT parameters
			if len(out_params) > 0:
				exec_str = exec_str + '\n' + TSQLParserTools.TabOut(tabcount, "INTO ")
				for param in out_params[:-1]:
					exec_str = exec_str + '\n' + TSQLParserTools.TabOut(tabcount+1, param.toDB2String() + ',')
				exec_str = exec_str + '\n' + TSQLParserTools.TabOut(tabcount+1, out_params[len(out_params)-1].toDB2String())
			
			# deal with IN parameters	
			if len(in_params) > 0:
				exec_str = exec_str + '\n' + TSQLParserTools.TabOut(tabcount, "USING ")
				for param in in_params[:-1]:
					exec_str = exec_str + '\n' + TSQLParserTools.TabOut(tabcount+1, param.toDB2String() + ',')
				exec_str = exec_str + '\n' + TSQLParserTools.TabOut(tabcount+1, in_params[len(in_params)-1].toDB2String())
			
		markup_str = markup_str + ")'"
		exec_str = exec_str + ';'

		t = ''
		t = t + "\n" + TSQLParserTools.TabOut(tabcount, "SET vg_exec_immediate = 'CALL " + proc_name_str + markup_str+";")
		t = t + "\n" + TSQLParserTools.TabOut(tabcount, "PREPARE vg_prepared_stmt FROM vg_exec_immediate;")
		t = t + "\n" + TSQLParserTools.TabOut(tabcount, exec_str)
		return t

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		t = "\n" + TSQLParserTools.TabOut(tabcount)
		if (this.renderAsJDBCCall()):
			t = t + "{call"
			open_bracket = "("
			close_bracket = ")}"
		else:
			t = t + "EXEC"
			open_bracket = " "
			close_bracket = ""

		if (this.return_variable is not None):
			t = t + " " + this.return_variable.toTSQLVariable() + " ="
		t = t + " " + this.proc_name.toTSQLString() + open_bracket
		for param in this.params:
			t = t + param.toTSQLString() + ", "
		if (len(this.params) > 0):
			t = t[0:-2]

		t = t + close_bracket
		return t

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		#
		# Standard stored proc calls can be rendered in one of three ways:
		#	proc(expr_1, ..., expr_n)								-- positional notation (order is important)
		#	proc(param_1 => expr_1, ..., expr_n => param_n)	-- named notation (order is unimportant)
		#	proc(expr_1, ..., param_n => expr_n)				-- mixed notation (order is important)
		#
		# For mixed notation the ordered parameters must preceded the named parameters. Basically,
		# try to avoid this if possible, it just confuses the issue.
		#
		t = "\n" + TSQLParserTools.TabOut(tabcount)
		if (this.renderAsJDBCCall()):
			t = t + "{call "
		elif (this.render_standalone == 1):
			t = t + "EXECUTE "

		if (this.return_variable is not None):
			t = t + this.return_variable.toPLSQLVariable() + " := "
		t = t + this.proc_name.toPLSQLString() + "("
		
		param_rs_list = this.getResultSets()
		total_param_count = len(this.params) + len(param_rs_list)
		
		# Parameter list
		count = total_param_count
		for param in this.params:
			t = t + param.toPLSQLString()
			total_param_count = total_param_count - 1
			if (total_param_count > 0):
				t = t + ", "

		# Ref cursor parameters if required
		for param_rs in param_rs_list:
			if( type(param_rs) is types.ListType ):
				t = t + param_rs[0].toPLSQLString()
			else:
				t = t + param_rs.toPLSQLString()
			total_param_count = total_param_count - 1
			if (total_param_count > 0):
				t = t + ", "
		
		if (this.renderAsJDBCCall()):
			t = t + ")}"
		else:
			t = t + ");"
		return t

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		if(this.is_recursive_call and len(this.params) > 0):
			return this.renderAsDB2PreparedStatement(tabcount, this.proc_name.toDB2String())
	
		t = "\n"

		if (this.renderAsJDBCCall()):
			t = t + "{call"
		else:
			t = t + "\n"
			if(this.is_recursive_call):
				t = t + TSQLParserTools.TabOut(tabcount, "SET vg_exec_immediate = 'CALL")
			else:
				t = t + TSQLParserTools.TabOut(tabcount, "CALL")
		t = t + " " + this.proc_name.toDB2String()

		if( len(this.params) == 0 ):
			if (this.renderAsJDBCCall()):
				return t + "}"
			else:
				if(this.is_recursive_call):
					t = t + "';" + "\n"
					t = t + TSQLParserTools.TabOut(tabcount,"EXECUTE IMMEDIATE vg_exec_immediate")
				return t + ";"

		t = t + " ("
		for param in this.params:
			t = t + param.toDB2String() + ", "
		if (len(this.params) > 0):
			t = t[0:-2]

		if (this.renderAsJDBCCall()):
			t = t + ")}"
		else:
			t = t + ");"

			# we need to use GET DIAGNOSTIC return_var = RETURN_STATUS if a value is returned
			if( this.return_variable is not None):
				t = t + "\n" + TSQLParserTools.TabOut(tabcount,"GET DIAGNOSTICS ")
				t = t + this.return_variable.toDB2Variable() + " = RETURN_STATUS;"

		return t

###############################################################################

# A specialization of ExecProcStatement for dealing with
# dynamic proc calls (i.e. EXEC @procname @p1, @p2 etc
#
# We introduce a few fundamental restrictions to ensure
# we can support this on other platforms.
# 1. The proc name variable must be of length 30 or less
# 2. The parameters must all be parameters (no literals)
# 3. The parameters may only be string or numeric types
# 4. Return values are not supported
# 5. We don't support any output parameters or resultsets
class ExecDynamicProcStatement(ExecProcStatement):
	#---------------------------------------------------------------------------
	def __init__(this, proc_name_var, block):
		ExecProcStatement.__init__(this, proc_name_var.toTSQLVariable(), None, block)
		this.proc_name_var = proc_name_var

	#---------------------------------------------------------------------------
	def getTargetProcName(this):
		return None

	#---------------------------------------------------------------------------
	def getResultSetCount(this):
		return 0

	#---------------------------------------------------------------------------
	def getResultSets(this):
		return []

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		t = "\n" + TSQLParserTools.TabOut(tabcount, "EXEC "+this.proc_name_var.toTSQLVariable())
		params = this.getParameters()
		if (len(params) > 0):
			t = t + " " + params[0].toTSQLString()
			for param in params[1:]:
				t = t + ", " + param.toTSQLString()
		return t

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		# This rather complex rendering of EXEC @proc @param ...
		# is necessary because we have no way of calling a procedure
		# with a name determined only at runtime. As a result we
		# are forced to build up dynamic SQL. Handling parameters
		# means knowing what their type is (only strings and numbers are
		# currently supported). For strings we need to quote the strings
		# but handle the case where the variable is NULL (in which case
		# quotes are undesirable).
		
		param_str = "("
		params = this.getParameters()
		if (len(params) > 0):
			separator = "'"
			for param in params[0:]:
				param_as_str = param.toPLSQLString()
				quotes = ("''")
				if (param.getExpr().getType() == EXPRESSION_TYPE_NUMERIC):
					# Note: PL/SQL supports implicit conversion between NUMBER and VARCHAR
					param_as_str = "CHAR("+param_as_str+")"
				else:
					# Strings must be quoted
					quotes = ("''''")
				param_str_fragment = "(CASE WHEN ("+ param.toPLSQLString() +" IS NULL) THEN 'NULL' ELSE ("+ quotes +" || "+ param_as_str + " || "+ quotes + ") END)" + " || '"
				param_str = param_str + separator +" || " + "\n" + TSQLParserTools.TabOut(tabcount+1, param_str_fragment)
				separator = ", '"
		param_str = param_str + ")"
		
		t = "\n" + TSQLParserTools.TabOut(tabcount, "EXECUTE IMMEDIATE "+this.proc_name_var.toPLSQLVariable()+" || '"+param_str+"';")
		return t

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		# See the toPLSQLString() method on this class
		# for an explanation of this logic.
		return this.renderAsDB2PreparedStatement(tabcount, "' || " +this.proc_name_var.toDB2Variable()+ " || '")

###############################################################################

class ExecImmediateStatement(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, expr, proc):
		SQLObject.__init__(this)
		this.expr = expr
		this.proc = proc
		
		if (this.expr.getType() != EXPRESSION_TYPE_STRING):
			raise InvalidArgType("EXECUTE()", this.expr.getType(), EXPRESSION_TYPE_STRING)

		# if the dynamic sql string is larger than 32672 then we need to use a 
		# CLOB for the variable. We use 32000 to be on the safe side.	
		if (len(expr.toDB2String()) > 32000):
			this.proc.setUsesClobForDynamicSql()

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "EXEC("+this.expr.toTSQLString()+")")

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, "EXECUTE IMMEDIATE("+this.expr.toPLSQLString()+");")
	
	#---------------------------------------------------------------------------
	def toDB2StringForClobExpression(this, expr, tabcount=1):
		return this.toDB2Expr(expr.root)
	
	#---------------------------------------------------------------------------
	def toDB2Expr(this, cur_node):
		# Give nodes a chance to 'replace' the entire expression rooted at the
		# current node
		s = cur_node.getReplacementDB2Expr()

		if (s is not None):
			return s

		s = ""
		if (isinstance(cur_node, Operator)):
			if (not cur_node.isUnaryExpression()):
				s = s + "("

		if (cur_node.getLeftChild() is not None):
			s = s + this.toDB2Expr(cur_node.getLeftChild())
			if (isinstance(cur_node, Operator)):
				s = s + cur_node.toDB2String()
		
		if (cur_node.getRightChild() is not None):
			s = s + this.toDB2Expr(cur_node.getRightChild())
			if (not cur_node.isUnaryExpression()):
				if (isinstance(cur_node, Operator)):
					s = s + ")"
				
		if (isinstance(cur_node, Operand)):
			s = s + "CAST(" + cur_node.toDB2String() + " AS CLOB) "
			
		return s

	#---------------------------------------------------------------------------
	# must assign the expression to a var to use EXECUTE IMMEDIATE in db2
	def toDB2String(this, tabcount=1):
		s = "\n" +TSQLParserTools.TabOut(tabcount,"SET vg_exec_immediate = ")
		if (this.proc.usesClobForDynamicSql()):
			exec_immediate_expr = this.toDB2StringForClobExpression(this.expr)
		else:
			exec_immediate_expr = this.expr.toDB2String()
		s = s + exec_immediate_expr + ";"
		# EXEC IMMEDIATE is the same as PREPARE ...; EXECUTE;
		s = s+"\n" + TSQLParserTools.TabOut(tabcount, "EXECUTE IMMEDIATE vg_exec_immediate;")
		return s;

###############################################################################

class Comment(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, comment):
		SQLObject.__init__(this)
		this.comment = comment

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, this.comment)
		
	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, this.comment)

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "\n" + TSQLParserTools.TabOut(tabcount, this.comment)

###############################################################################

class AbstractTableExpression(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this):
		SQLObject.__init__(this)
		
	#---------------------------------------------------------------------------
	def requiresUpdateLock(this):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".requiresUpdateLock()"

	#---------------------------------------------------------------------------
	def requiresHoldLock(this):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".requiresHoldLock()"
	
	#---------------------------------------------------------------------------
	def requiresNoLock(this):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".requiresNoLock()"

###############################################################################

class SimpleTableExpression(AbstractTableExpression):
	HINT_TYPES = \
		{
			# INDEX hints are a special case
			"FASTFIRSTROW"			: 1,
			"HOLDLOCK"				: 1,
			"READCOMMITTED"		: 1,
			"READPAST"				: 1,
			"READUNCOMMITTED"		: 1,
			"REPEATABLEREAD"		: 1,
			"SERIALIZABLE"			: 1,
			"NOLOCK"					: 1,
			"ROWLOCK"				: 1,
			"PAGLOCK"				: 1,
			"TABLOCK"				: 1,
			"TABLOCKX"				: 1,
			"UPDLOCK"				: 1,
			"XLOCK"					: 1
		}

	#---------------------------------------------------------------------------
	def __init__(this, name, synonym):
		AbstractTableExpression.__init__(this)
		this.name = name
		this.synonym = synonym
		this.hints = []
		this.index_hints = []

	#---------------------------------------------------------------------------
	def getName(this):
		return this.name

	#---------------------------------------------------------------------------
	def isValidHintType(this, type):
		return SimpleTableExpression.HINT_TYPES.has_key(string.upper(type))

	#---------------------------------------------------------------------------
	def addHint(this, type):
		if (not this.isValidHintType(type)):
			raise InvalidHintType(type)
		this.hints.append(string.upper(type))

	#---------------------------------------------------------------------------
	def addIndexHint(this, index_name):
		this.index_hints.append(index_name)

	#---------------------------------------------------------------------------
	def requiresUpdateLock(this):
		if ("UPDLOCK" in this.hints):
			return True
		return False
		
	#---------------------------------------------------------------------------
	def requiresHoldLock(this):
		if ("HOLDLOCK" in this.hints):
			return True
		return False
		
	#---------------------------------------------------------------------------
	def requiresNoLock(this):
		if("NOLOCK" in this.hints):
			return True
		return False

	#---------------------------------------------------------------------------
	def isSingleTable(this, test_name):
		if (string.upper(this.name) == string.upper(test_name)):
			return 1
		return 0
	
	#---------------------------------------------------------------------------
	def usesTempTable(this):
		if(this.name.getObject()[0] == '#'):
			return True
		return False

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=0):
		s = this.name.toTSQLString()
		if (this.synonym is not None):
			s = s + " AS "+this.synonym
		(prefix, suffix) = ("","")
		hints_list = []
		if (len(this.index_hints) > 0):
			(prefix, suffix) = (" (",")")
			hints_list.append("INDEX(" + string.join(this.index_hints, ", ") + ")")
		if (len(this.hints) > 0):
			(prefix, suffix) = (" (",")")
			for hint in this.hints:
				hints_list.append(hint)
		if (prefix != ""):
			prefix = " WITH" + prefix
		s = s + prefix + string.join(hints_list, ", ") + suffix
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=0):
		# cater for temporary tables
		if( this.name.getObject()[0] == "#" ):
			if (this.name.getSchema() is not None):
				raise "Qualified temp table in another schema unsupported"
			s = TB_TEMPORARY_TABLE_PREFIX + this.name.getObject()[1:]
		else:
			s = this.name.toPLSQLString()

		if (this.synonym is not None):
			s = s + " "+this.synonym
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=0):
		# cater for temporary tables
		if( this.name.getObject()[0] == "#" ):
			if (this.name.getSchema() is not None):
				raise "Qualified temp table in another schema unsupported"
			s = "SESSION."+TB_TEMPORARY_TABLE_PREFIX + this.name.getObject()[1:]
		else:
			s = this.name.toDB2String()
		
		if (this.synonym is not None):
			s = s + " AS "+this.synonym
		return s

###############################################################################

class JoinedTableExpression(AbstractTableExpression):
	#---------------------------------------------------------------------------
	def __init__(this, left, join_type, right, condition):
		AbstractTableExpression.__init__(this)
		this.left_expr = left
		this.join_type = join_type
		this.right_expr = right
		this.on_condition = condition

	#---------------------------------------------------------------------------
	def setLeftTableExpression(this, expr):
		this.left_expr = expr

	#---------------------------------------------------------------------------
	def setRightTableExpression(this, expr):
		this.right_expr = expr

	#---------------------------------------------------------------------------
	def setJoinCondition(this, condition):
		this.on_condition = condition

	#---------------------------------------------------------------------------
	def isSingleTable(this, test_name):
		return 0

	#---------------------------------------------------------------------------
	def usesTempTable(this):
		left = False
		if (this.left_expr is not None):
			left = this.left_expr.usesTempTable()
		
		right = False
		if (this.right_expr is not None):
			right = this.right_expr.usesTempTable()

		return (right or left)
		
	#---------------------------------------------------------------------------
	def requiresUpdateLock(this):
		left_req = False
		if (this.left_expr is not None):
			left_req = this.left_expr.requiresUpdateLock()
			
		right_req = False
		if (this.right_expr is not None):
			right_req = this.right_expr.requiresUpdateLock()
			
		return(left_req or right_req)

	#---------------------------------------------------------------------------
	def requiresHoldLock(this):
		left_req = False
		if (this.left_expr is not None):
			left_req = this.left_expr.requiresHoldLock()
			
		right_req = False
		if (this.right_expr is not None):
			right_req = this.right_expr.requiresHoldLock()
			
		return(left_req or right_req)

	#---------------------------------------------------------------------------
	def requiresNoLock(this):
		left_req = False
		if (this.left_expr is not None):
			left_req = this.left_expr.requiresNoLock()
			
		right_req = False
		if (this.right_expr is not None):
			right_req = this.right_expr.requiresNoLock()
			
		return(left_req or right_req)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "("+this.left_expr.toTSQLString(tabcount)
		if (this.join_type is not None):
			s = s + " " + this.join_type + " " + this.right_expr.toTSQLString(tabcount)
			if (this.on_condition is not None):
				s = s + " ON " + this.on_condition.toTSQLString()
		s = s + ")"
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		(l_bracket,r_bracket) = ("(",")")
		s = l_bracket+this.left_expr.toPLSQLString(tabcount)
		if (this.join_type is not None):
			s = s + "\n" + TSQLParserTools.TabOut(tabcount-1, this.join_type)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount, this.right_expr.toPLSQLString(tabcount))
			if (this.on_condition is not None):
				s = s + " ON " + this.on_condition.toPLSQLString()
		s = s + r_bracket
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		brackets = ("(",")")
		s = this.left_expr.toDB2String(tabcount)
		if (this.join_type is not None):
			if( this.join_type == "CROSS JOIN" ):	
				# DB2 doesn't like nested cross joins that use brackets (e.g. ((t1,t2),t3)
				brackets = ("","")
				s = s + " , " + this.right_expr.toDB2String(tabcount)	
			else:	
				s = s + " " + this.join_type + " " + this.right_expr.toDB2String(tabcount)
			if (this.on_condition is not None):
				s = s + " ON " + this.on_condition.toDB2String()
		return brackets[0] + s + brackets[1]

###############################################################################

class ExpressionTree(SQLObject):
	#---------------------------------------------------------------------------
	def __init__(this, block=None):
		SQLObject.__init__(this)
		this.root = None
		this.last_operator_node = None
		this.last_operand_node = None
		
		if (block is not None):
			this.setCurrentBlock(block)

	#---------------------------------------------------------------------------
	def getRoot(this):
		return this.root

	#---------------------------------------------------------------------------
	def getType(this):
		return this.root.getType()

	#---------------------------------------------------------------------------
	def isCoercibleBooleanType(this):
		return this.root.isCoercibleBooleanType()

	#---------------------------------------------------------------------------
	def isBooleanType(this):
		return this.root.isBooleanType()

	#---------------------------------------------------------------------------
	def isEqualsNullTest(this):
		if (isinstance(this.root, Operator)):
			return this.root.isEqualsNullTest()
		return 0
		
	#---------------------------------------------------------------------------
	def isExistsTest(this):
		return this.root.isExistsTest()

	#---------------------------------------------------------------------------
	def isFunctionCall(this, fn_name):
		if (not isinstance(this.root, FunctionOperand)):
			return False
		if (this.root.getName().upper() != fn_name):
			return False
		return True

	#---------------------------------------------------------------------------
	def isVariable(this):
		if (not isinstance(this.root, VariableOperand)):
			return 0
		if (this.root.getLeftChild() is not None):
			return 0
		if (this.root.getRightChild() is not None):
			return 0
		return 1

	#---------------------------------------------------------------------------
	def isSpecialVariable(this, name=None):
		if (not isinstance(this.root, SpecialVariableOperand)):
			return 0
		if (this.root.getLeftChild() is not None):
			return 0
		if (this.root.getRightChild() is not None):
			return 0
		if (name is not None):
			if (this.root.getName() == name):
				return 1
			return 0
		return 1

	#---------------------------------------------------------------------------
	# Returns True if this expression is of the form
	# @var <bool expr> @var
	# (i.e. a comparison where the lhs and rhs are the same variable)
	def isIdenticalVariableComparison(this):
		if (not this.isBooleanType()):
			return False
		
		lhs = this.root.getLeftChild()
		rhs = this.root.getRightChild()
		
		if ((lhs is None) or (not isinstance(lhs, VariableOperand))):
			return False
		if ((rhs is None) or (not isinstance(rhs, VariableOperand))):
			return False
			
		if (lhs.toTSQLString().upper() != rhs.toTSQLString().upper()):
			return False	
		
		return True

	#---------------------------------------------------------------------------
	# Returns True if this expression is of the form
	# literal <bool expr> literal
	# (i.e. a comparison where the lhs and rhs are the same literal)
	def isIdenticalLiteralComparison(this):
		if (not this.isBooleanType()):
			return False
		
		lhs = this.root.getLeftChild()
		rhs = this.root.getRightChild()
		
		if ((lhs is None) or (not isinstance(lhs, LiteralOperand))):
			return False
		if ((rhs is None) or (not isinstance(rhs, LiteralOperand))):
			return False
			
		if (lhs.toTSQLString().upper() != rhs.toTSQLString().upper()):
			return False	
		
		return True
	#---------------------------------------------------------------------------
	def isLiteralValue(this, value, case_insensitive=0):
		return this.root.isLiteralValue(value, case_insensitive)

	#---------------------------------------------------------------------------
	def isPositiveIntegerLiteral(this):
		if (isinstance(this.root, LiteralOperand)):
			try:
				test = int(this.root.getValue())
				if (test <= 0):
					return False
				return True
			except ValueError:
				return False
		return False

	#---------------------------------------------------------------------------
	def isSelectStatement(this):
		return isinstance(this.root, SelectOperand)

	#---------------------------------------------------------------------------
	def isSelectStatementWithNonPortablePredicateHints(this):
		if(this.isSelectStatement()):
			return this.root.usesNonPortableTableHints()
		return False
	
	#---------------------------------------------------------------------------
	def isIsolatedBooleanNameTest(this):
		return this.root.isIsolatedBooleanNameTest()

	#---------------------------------------------------------------------------
	def isTableNameTest(this):
		return this.root.isTableNameTest()

	#---------------------------------------------------------------------------
	def isProcNameTest(this):
		return this.root.isProcNameTest()

	#---------------------------------------------------------------------------
	def isViewNameTest(this):
		return this.root.isViewNameTest()

	#---------------------------------------------------------------------------
	def isCurrentOfTest(this):
		if (isinstance(this.root, CurrentOfOperand)):
			return this.root.getCursor()
		return None

	#---------------------------------------------------------------------------
	def addOperand(this, node):
		if (this.root is None):
			this.root = node
		else:
			right_most_child = this.root
			while(right_most_child.getRightChild() is not None):
				right_most_child = right_most_child.getRightChild()
			right_most_child.addChild(node)

	#---------------------------------------------------------------------------
	def addOperator(this, node):
		if (this.root is None):
			this.root = node
		else:
			if (isinstance(this.root, Operand)):
				node.setLeftChild(this.root)
				this.root = node
			else:
				right_most_root = this.root
				# We want the first right child (possibly the root) that
				# 1. Of higher precedence than the node being added
				# 2. Or was originally added as the root of another expression (i.e. was bracketed)
				while((right_most_root.getRightChild() is not None) and (not right_most_root.wasARoot()) and (node.getPrecedence() > right_most_root.getPrecedence())):
					right_most_root = right_most_root.getRightChild()
					
				if (right_most_root == this.root):
					# We're replacing the root
					node.setLeftChild(this.root)
					this.root = node
				else:
					right_most_root.getParent().setRightChild(node)
					node.setLeftChild(right_most_root)

	#---------------------------------------------------------------------------
	def addExpressionTree(this, subtree):
		subtree.root.flagAsRoot()
		if (this.root is None):
			this.root = subtree.root
		else:
			right_most_child = this.root
			while(right_most_child.getRightChild() is not None):
				right_most_child = right_most_child.getRightChild()
			right_most_child.setRightChild(subtree.root)

	#---------------------------------------------------------------------------
	def toTSQLExpr(this, cur_node):
		s = ""
		
		parent_node = cur_node.getParent()
		
		if (isinstance(cur_node, Operator)):
			if (not cur_node.isUnaryExpression()):
				if (parent_node is not None):
					parent_prec_differs = parent_node.getOperatorPrecedence(parent_node.getName()) != cur_node.getOperatorPrecedence(cur_node.getName())
					if (parent_prec_differs or cur_node.wasARoot()):
						s = s + "("

		if (cur_node.getLeftChild() is not None):
			s = s + this.toTSQLExpr(cur_node.getLeftChild())
			if (isinstance(cur_node, Operator)):
				s = s + cur_node.toTSQLString()
		
		if (cur_node.getRightChild() is not None):
			s = s + this.toTSQLExpr(cur_node.getRightChild())
		
			if (isinstance(cur_node, Operator)):
				if (not cur_node.isUnaryExpression()):
					if (parent_node is not None):
						parent_prec_differs = parent_node.getOperatorPrecedence(parent_node.getName()) != cur_node.getOperatorPrecedence(cur_node.getName())
						if (parent_prec_differs or cur_node.wasARoot()):
							s = s + ")"
			
		if (isinstance(cur_node, Operand)):
			s = s + cur_node.toTSQLString()
					
		return s

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return this.toTSQLExpr(this.root)
		
	#---------------------------------------------------------------------------
	def toTree(this, name=''):
		print '='*50 + '|' + name
		this.root.toTree()
		print '='*50

	#---------------------------------------------------------------------------
	def toPLSQLExpr(this, cur_node):
		# Give nodes a chance to 'replace' the entire expression rooted at the
		# current node
		s = cur_node.getReplacementPLSQLExpr()
		if (s is not None):
			return s
		
		s = ""
		if (isinstance(cur_node, Operator)):
			if (not cur_node.isUnaryExpression()):
				s = s + "("

		if (cur_node.getLeftChild() is not None):
			s = s + this.toPLSQLExpr(cur_node.getLeftChild())
			if (isinstance(cur_node, Operator)):
				s = s + cur_node.toPLSQLString()
		
		if (cur_node.getRightChild() is not None):
			s = s + this.toPLSQLExpr(cur_node.getRightChild())
			if (not cur_node.isUnaryExpression()):
				if (isinstance(cur_node, Operator)):
					s = s + ")"
				
		if (isinstance(cur_node, Operand)):
			s = s + cur_node.toPLSQLString()
			
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return this.toPLSQLExpr(this.root)

	#---------------------------------------------------------------------------
	def toDB2Expr(this, cur_node):
		# Give nodes a chance to 'replace' the entire expression rooted at the
		# current node
		s = cur_node.getReplacementDB2Expr()

		if (s is not None):
			return s

		s = ""
		if (isinstance(cur_node, Operator)):
			if (not cur_node.isUnaryExpression()):
				s = s + "("

		if (cur_node.getLeftChild() is not None):
			s = s + this.toDB2Expr(cur_node.getLeftChild())
			if (isinstance(cur_node, Operator)):
				s = s + cur_node.toDB2String()
		
		if (cur_node.getRightChild() is not None):
			s = s + this.toDB2Expr(cur_node.getRightChild())
			if (not cur_node.isUnaryExpression()):
				if (isinstance(cur_node, Operator)):
					s = s + ")"
				
		if (isinstance(cur_node, Operand)):
			s = s + cur_node.toDB2String()
			
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return this.toDB2Expr(this.root)

###############################################################################

class ExpressionNode(SQLObject):
	# Value of 1 indicates true boolean, value of 0 indicates
	# coercible to a boolean
	VALID_BOOL_TYPES = \
		{
			EXPRESSION_TYPE_NUMERIC : 0,
			EXPRESSION_TYPE_BOOLEAN : 1
		}

	#---------------------------------------------------------------------------
	def __init__(this):
		SQLObject.__init__(this)
		this.parent = None
		this.left = None
		this.right = None
		this.was_a_root = False
		
	#---------------------------------------------------------------------------
	def flagAsRoot(this):
		this.was_a_root = True

	#---------------------------------------------------------------------------
	def wasARoot(this):
		return this.was_a_root

	#---------------------------------------------------------------------------
	def getLeftChild(this):
		return this.left

	#---------------------------------------------------------------------------
	def getRightChild(this):
		return this.right

	#---------------------------------------------------------------------------
	def getParent(this):
		return this.parent

	#---------------------------------------------------------------------------
	def setLeftChild(this, left):
		left.setParent(this)
		this.left = left

	#---------------------------------------------------------------------------
	def setRightChild(this, right):
		right.setParent(this)
		this.right = right

	#---------------------------------------------------------------------------
	def setParent(this, parent):
		this.parent = parent

	#---------------------------------------------------------------------------
	def addChild(this, child):
		if (this.left is None):
			this.left = child
			child.setParent(this)
		elif (this.right is None):
			this.right = child
			child.setParent(this)
		else:
			raise "Left and right child nodes are already occupied adding "+str(child)

	#---------------------------------------------------------------------------
	def getName(this):
		raise AbstractMethod(this, "getName")

	#---------------------------------------------------------------------------
	def isUnaryExpression(this):
		if (isinstance(this, Operator)):
			if (Operator.UNARY_OPERATORS.has_key(this.getName())):
				if ((this.left is not None) and (this.left.isLiteralValue(""))):
					return True
		return False

	#---------------------------------------------------------------------------
	def isCoercibleBooleanType(this):
		if (not this.isBooleanType()):
			return 0
		return ExpressionNode.VALID_BOOL_TYPES[this.getType()] == 0

	#---------------------------------------------------------------------------
	def isBooleanType(this):
		return ExpressionNode.VALID_BOOL_TYPES.has_key(this.getType())

	#---------------------------------------------------------------------------
	def isLiteralEqualsStringLiteralTest(this, literal, string_literal):
		return 0

	#---------------------------------------------------------------------------
	def isTableNameTest(this):
		return None

	#---------------------------------------------------------------------------
	def isProcNameTest(this):
		return None

	#---------------------------------------------------------------------------
	def isViewNameTest(this):
		return None

	#---------------------------------------------------------------------------
	def getType(this):
		raise AbstractMethod(this, "getType")

	#---------------------------------------------------------------------------
	def isLiteralValue(this, test_value, case_insensitive=0):
		return False
	
	#---------------------------------------------------------------------------
	def isExistsTest(this):
		if ((this.left is not None) and (this.left.isExistsTest())):
			return 1
		if ((this.right is not None) and (this.right.isExistsTest())):
			return 1
		return 0

	#---------------------------------------------------------------------------
	def getDepth(this):
		if (this.parent is None):
			return 0
		return 1 + this.getDepth()

	#---------------------------------------------------------------------------
	def toTree(this, depth=0):
		if (this.right is not None):
			this.right.toTree(depth+1)
		v = this.toTSQLString()
		padding = 5-len(v) + 2 * depth
		print ('-'*(2*depth)) + (' '*(5-len(v))) + v
		if (this.left is not None):
			this.left.toTree(depth+1)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		raise AbstractMethod(this, "toTSQLString")

	#---------------------------------------------------------------------------
	def getReplacementPLSQLExpr(this):
		return None

	#---------------------------------------------------------------------------
	def getReplacementDB2Expr(this):
	  return None

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		raise AbstractMethod(this, "toPLSQLString")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		raise AbstractMethod(this, "toDB2String")

	#---------------------------------------------------------------------------
	# Returns an ExpressionTree with this as the root
	def toExpressionTree(this):
		expr = ExpressionTree()
		expr.root = this
		return expr

###############################################################################

class Operator(ExpressionNode):
	OPERATOR_SYNONYMS = \
		{
			"!="			: "<>"
		}

	UNARY_OPERATORS = \
	{
		"+"			: 1,
		"-"			: 1,
		"~"			: 1,
		"NOT"			: 1
	}
	
	#
	# A value of None indicates that the operator type
	# is determined by the left operand
	#
	VALID_OPERATORS = \
		{
			"IS"					: EXPRESSION_TYPE_BOOLEAN,
			"IS NOT"				: EXPRESSION_TYPE_BOOLEAN,
			"ALL"             : 1,
			"ANY"             : 1,
			"NOT IN"          : EXPRESSION_TYPE_BOOLEAN,
			"IN"              : EXPRESSION_TYPE_BOOLEAN,
			"LIKE"            : EXPRESSION_TYPE_BOOLEAN,
			"NOT LIKE"        : EXPRESSION_TYPE_BOOLEAN,
			"OR"              : EXPRESSION_TYPE_BOOLEAN,
			"SOME"            : 1,
			"AND"             : EXPRESSION_TYPE_BOOLEAN,
			"NOT"             : EXPRESSION_TYPE_BOOLEAN,
			"^"               : EXPRESSION_TYPE_NUMERIC,
			"&"               : EXPRESSION_TYPE_NUMERIC,
			"|"               : EXPRESSION_TYPE_NUMERIC,
			"="               : EXPRESSION_TYPE_BOOLEAN,
			">"               : EXPRESSION_TYPE_BOOLEAN,
			"<"               : EXPRESSION_TYPE_BOOLEAN,
			">="              : EXPRESSION_TYPE_BOOLEAN,
			"<="              : EXPRESSION_TYPE_BOOLEAN,
			"<>"              : EXPRESSION_TYPE_BOOLEAN,
			"!="              : EXPRESSION_TYPE_BOOLEAN,
			"!>"              : EXPRESSION_TYPE_BOOLEAN,
			"!<"              : EXPRESSION_TYPE_BOOLEAN,
			"+"               : None,
			"-"               : EXPRESSION_TYPE_NUMERIC,
			"-"               : EXPRESSION_TYPE_NUMERIC,
			"*"               : EXPRESSION_TYPE_NUMERIC,
			"/"               : EXPRESSION_TYPE_NUMERIC,
			"%"               : EXPRESSION_TYPE_NUMERIC
		}

	#
	# The docs place IN and LIKE at the same level as OR. I don't see how this can possibly be
	# the case since SQL Server correctly evaluates this:
	# 		a < b AND s LIKE 'test'
	# as
	#		(a < b) AND (s LIKE 'test').
	#
	PRECEDENCE_LIST = \
		[
			# Ordered lowest to highest
			["ALL","ANY","BETWEEN","OR","SOME"],
			["AND"],														# Boolean
			["IN","LIKE"],
			["UNARY_NOT", "NOT"],									# Unary
			["^","&","|"],
			["NOT IN","NOT LIKE","IS NOT","IS","=",">","<",">=","<=","<>","!=","!>","!<"],
			["+","-"],
			["*","/","%"],
			["UNARY_+", "UNARY_-", "UNARY_~"]					# Unary
		]
		
	RENDER_AS = \
		{
			"IS"			: " IS ",
			"IS NOT" 	: " IS NOT ",
			"NOT IN" 	: " NOT IN ",
			"NOT LIKE" 	: " NOT LIKE ",
			"IN"			: " IN ",
			"OR"			: " OR ",
			"AND"			: " AND ",
			"LIKE"		: " LIKE ",
			"NOT"			: "NOT ",
			"<>"			: " <> ",
			"="			: " = ",
			"<"			: " < ",
			"<="			: " <= ",
			">"			: " > ",
			">="			: " >= ",
			"&"			: " & ",
			
			# PL/SQL operators
			"||"			: " || "
		}
	
	#---------------------------------------------------------------------------
	def __init__(this, operator):
		ExpressionNode.__init__(this)
		this.operator = string.upper(operator)
		if (Operator.OPERATOR_SYNONYMS.has_key(this.operator)):
			this.operator = Operator.OPERATOR_SYNONYMS[this.operator]
		this.precedence = None

	#---------------------------------------------------------------------------
	def getOperatorPrecedence(this, operator):
		p = 0
		for opers in Operator.PRECEDENCE_LIST:
			for oper in opers:
				if operator == oper:
					return p
			p = p + 1
			
		raise "Failed to determine operator precedence for '"+operator+"'"

	#---------------------------------------------------------------------------
	def getPrecedence(this):
		if (this.precedence is not None):
			return this.precedence
			
		this.precedence = this.getOperatorPrecedence(this.operator)
		return this.precedence

	#---------------------------------------------------------------------------
	def setUnaryOperator(this):
		if (this.operator[0:6] == "UNARY_"):
			return
		this.precedence = this.getOperatorPrecedence("UNARY_"+this.operator)

	#---------------------------------------------------------------------------
	def getType(this):
		type = Operator.VALID_OPERATORS[this.operator]
		if (type is not None):
			return type
		type = this.left.getType()
		if (type != EXPRESSION_TYPE_UNKNOWN):
			return type
		return this.right.getType()

	#---------------------------------------------------------------------------
	def getName(this):
		return this.operator

	#---------------------------------------------------------------------------
	# Returns the literal child not equal to the give literal value. Assumes a lot
	def getOtherLiteral(this, literal, case_insensitive=0):
		if (case_insensitive == 0):
			if (string.upper(this.left.getValue()) == string.upper(literal)):
				return this.right
			else:
				return this.left
		else:
			if (this.left.getValue() == literal):
				return this.right
			else:
				return this.left

	#---------------------------------------------------------------------------
	def isEqualsNullTest(this):
		if (this.operator == "="):
			if (this.left.isLiteralValue("NULL")):
				return 1
			if (this.right.isLiteralValue("NULL")):
				return 1
		return 0

	#---------------------------------------------------------------------------
	def isLiteralEqualsStringLiteralTest(this, literal, string_literal=None):
		if (this.operator == "="):
			if ((this.left.isLiteralValue(literal)) and \
				 ((string_literal is None) or (this.right.isLiteralValue("'"+string_literal+"'")))):
				return 1
			if (((string_literal is None) or (this.left.isLiteralValue("'"+string_literal+"'"))) and \
				 (this.right.isLiteralValue(literal))):
				return 1
		return 0

	#---------------------------------------------------------------------------
	# Returns 1 if this is a boolean operator involving only the name column
	# Otherwise 0
	def isIsolatedBooleanNameTest(this):
		expr_type = Operator.VALID_OPERATORS[this.operator]
		if (expr_type == EXPRESSION_TYPE_BOOLEAN):
			if ((this.left.isLiteralValue("name")) and \
				 (isinstance(this.right, LiteralOperand))):
				return 1
			if ((this.right.isLiteralValue("name")) and \
				 (isinstance(this.left, LiteralOperand))):
				return this.right.getOtherLiteral("name")
		return 0

	#---------------------------------------------------------------------------
	def isTypedNameTest(this, tsql_type):
		if (this.operator == "AND"):
			if ((this.left.isLiteralEqualsStringLiteralTest("name") == 1) and \
				 (this.right.isLiteralEqualsStringLiteralTest("type", tsql_type) == 1)):
				return this.left.getOtherLiteral("name")
			if ((this.right.isLiteralEqualsStringLiteralTest("name") == 1) and \
				 (this.left.isLiteralEqualsStringLiteralTest("type", tsql_type) == 1)):
				return this.right.getOtherLiteral("name")
		return None

	#---------------------------------------------------------------------------
	# Returns the table name if this evalutes to (name = 'anything') AND (type = 'U')
	# or None if not a table name test
	def isTableNameTest(this):
		return this.isTypedNameTest("U")

	#---------------------------------------------------------------------------
	# Returns the table name if this evalutes to (name = 'anything') AND (type = 'P')
	# or None if not a proc name test
	def isProcNameTest(this):
		return this.isTypedNameTest("P")

	#---------------------------------------------------------------------------
	# Returns the table name if this evalutes to (name = 'anything') AND (type = 'V')
	# or None if not a view name test
	def isViewNameTest(this):
		return this.isTypedNameTest("V")

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		if (Operator.RENDER_AS.has_key(this.operator)):
			return Operator.RENDER_AS[this.operator]
		return this.operator

	#---------------------------------------------------------------------------
	def getReplacementPLSQLExpr(this):
		# Bitwise AND
		if (this.operator == "&"):
			PLSQL_RAW_TO_NUM = "UTL_RAW.CAST_TO_NUMBER"
			PLSQL_AND = "UTL_RAW.BIT_AND"
			PLSQL_NUM_TO_RAW = "UTL_RAW.CAST_FROM_NUMBER"
			lhs = this.getLeftChild().toExpressionTree()
			rhs = this.getRightChild().toExpressionTree()
			return PLSQL_RAW_TO_NUM+"("+PLSQL_AND+"("+PLSQL_NUM_TO_RAW+"("+lhs.toPLSQLString()+"), "+PLSQL_NUM_TO_RAW+"("+rhs.toPLSQLString()+")))"

		# Modulus division
		if (this.operator == "%"):
			lhs = this.getLeftChild().toExpressionTree()
			rhs = this.getRightChild().toExpressionTree()
			return "MOD("+lhs.toPLSQLString()+","+rhs.toPLSQLString()+")"

		return ExpressionNode.getReplacementPLSQLExpr(this)

	#---------------------------------------------------------------------------
	def checkBitwiseOperands(this, lhs, rhs, operator):
		if( lhs.getType() != EXPRESSION_TYPE_NUMERIC and rhs.getType() != EXPRESSION_TYPE_NUMERIC ):
			if( lhs.getType() != EXPRESSION_TYPE_UNKNOWN and rhs.getType() != EXPRESSION_TYPE_UNKNOWN ): 
				raise Unimplemented(
			  		"Bitwise (" + operator + ") is only supported for integers ",
			  		"Afraid, you will have to do this guy manually - (" \
					+lhs.toTSQLString() + " " + this.operator  + " " + rhs.toTSQLString() + ")" )

	#---------------------------------------------------------------------------
	def getReplacementDB2Expr(this):
		# Modulus division
		if (this.operator == "%"):
			lhs = this.getLeftChild().toExpressionTree()
			rhs = this.getRightChild().toExpressionTree()
			return "MOD("+lhs.toDB2String()+","+rhs.toDB2String()+")"

		# bitwise and
		if( this.operator == "&"):
			lhs = this.getLeftChild().toExpressionTree()
			rhs = this.getRightChild().toExpressionTree()
			this.checkBitwiseOperands(lhs,rhs,this.operator)
			return "PDF_AND("+lhs.toDB2String()+","+rhs.toDB2String()+")"
		
		# bitwise or
		if( this.operator == "|"):
			lhs = this.getLeftChild().toExpressionTree()
			rhs = this.getRightChild().toExpressionTree()
			this.checkBitwiseOperands(lhs,rhs,this.operator)
			return "PDF_OR("+lhs.toDB2String()+","+rhs.toDB2String()+")"

		# bitwise xor
		if( this.operator == "^"):
			lhs = this.getLeftChild().toExpressionTree()
			rhs = this.getRightChild().toExpressionTree()
			this.checkBitwiseOperands(lhs,rhs,this.operator)
			return "PDF_XOR("+lhs.toDB2String()+","+rhs.toDB2String()+")"

		return ExpressionNode.getReplacementDB2Expr(this)

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		op = this.operator
		if ((op == "+") and (this.getType() == EXPRESSION_TYPE_STRING)):
			op = "||"
		
		if (Operator.RENDER_AS.has_key(op)):
			return Operator.RENDER_AS[op]
		return op

	#---------------------------------------------------------------------------
	def __str__(this):
		return "Operator["+this.operator+"; "+str(this.getPrecedence())+"]"

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		op = this.operator
		if ((op == "+") and (this.getType() == EXPRESSION_TYPE_STRING)):
			return "||"

		if (Operator.RENDER_AS.has_key(this.operator)):
			return Operator.RENDER_AS[this.operator]
		return this.operator

###############################################################################

# Provides a base type for all operands
class Operand(ExpressionNode):
	#---------------------------------------------------------------------------
	def __init__(this):
		ExpressionNode.__init__(this)

###############################################################################

class LiteralOperand(Operand):
	#---------------------------------------------------------------------------
	def __init__(this, value):
		Operand.__init__(this)
		this.value = value
		this.allow_empty_string = False

	#---------------------------------------------------------------------------
	def getValue(this):
		return this.value

	#---------------------------------------------------------------------------
	def getType(this):
		if (string.upper(this.value) == "CURRENT_TIMESTAMP"):
			return EXPRESSION_TYPE_DATETIME
		
		if (string.upper(this.value) == "NULL"):
			return EXPRESSION_TYPE_NULL

		if (len(this.value) > 0):
			if ((this.value[0] == "'") or ((len(this.value) > 1) and (this.value[0:1] == "N'"))):
				return EXPRESSION_TYPE_STRING
		
		try:
			test = float(this.value)
			return EXPRESSION_TYPE_NUMERIC
		except ValueError:
			return EXPRESSION_TYPE_UNKNOWN

	#---------------------------------------------------------------------------
	def isLiteralValue(this, test_value, case_sensitive=0):
		if (case_sensitive == 0):
			if (string.upper(test_value) == string.upper(this.value)):
				return True
		else:
			if (test_value == this.value):
				return True
		return False

	#---------------------------------------------------------------------------
	def setAllowEmptyString(this, allow_empty_string):
		this.allow_empty_string = allow_empty_string

	#---------------------------------------------------------------------------
	def isEmptyString(this):
		if (this.getType() == EXPRESSION_TYPE_STRING):
			if (this.isLiteralValue("''")):
				return 1
		return 0

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return this.value

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		if ((len(this.value) > 2) and (this.value[0:2] == '0x')):
			# Oracle doesn't support hex literals, we assume performance
			# is more important than readability and convert them to decimal literals
			decimal_literal = str(eval(this.value))
			if (len(decimal_literal) > 19):
				return "HEXTORAW('"+this.value[2:]+"')"
			return decimal_literal

		if (this.isEmptyString()):
			# Oracle treats '' as NULL. We typically don't want this. The parser has
			# issued a warning but we'll convert it to ' ' which SQL Server treats '' as
			# internally anyway (apparently).
			if (this.allow_empty_string):
				return "''"
			else:
				return "' '"
		
		return this.value

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		if ((len(this.value) > 2) and (this.value[0:2] == '0x')):
			# DB2 doesn't support hex literals, we assume performance
			# is more important than readability and convert them to decimal literals
			# with one caveat: literals with more than 19 digits (the max for a BIGINT)
			# are assumed to be targeting a BLOB column or variable and are recast
			# using the BLOB function. This is because literals with more than 31
			# characters are not supported anyway, and would need this handling, so
			# to simplify things we treat anything longer than 19 digits in the same
			# way.
			decimal_literal = str(eval(this.value))
			if (len(decimal_literal) > 19):
				return "BLOB(x'"+this.value[2:]+"')"
			return decimal_literal
	
		return this.value

	#---------------------------------------------------------------------------
	def __str__(this):
		return "LiteralOperand["+this.value+"]"
		
###############################################################################
class DistinctLiteralOperand(LiteralOperand):

	#---------------------------------------------------------------------------
	def __init__(this, expr):
		LiteralOperand.__init__(this, "DISTINCT")
		this.expr = expr

	#---------------------------------------------------------------------------
	def getExpr(this):
		return this.expr
		
	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "DISTINCT "+this.expr.toTSQLString()

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "DISTINCT "+this.expr.toPLSQLString()

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "DISTINCT "+this.expr.toDB2String()

###############################################################################

class TempTableColumnOperand(LiteralOperand):
	#---------------------------------------------------------------------------
	def __init__(this, value):
		LiteralOperand.__init__(this, value)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return this.value

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return TB_TEMPORARY_TABLE_PREFIX + this.value[1:]				 

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return 'SESSION.'+TB_TEMPORARY_TABLE_PREFIX + this.value[1:]	

	#---------------------------------------------------------------------------
	def __str__(this):
		return "TempTableColumnOperand[" + this.value + "]"

###############################################################################

class VariableOperand(Operand):
	#---------------------------------------------------------------------------
	def __init__(this, variable):
		Operand.__init__(this)
		this.variable = variable

	#---------------------------------------------------------------------------
	def getVariable(this):
		return this.variable

	#---------------------------------------------------------------------------
	def getType(this):
		return this.variable.getType()
	
	#---------------------------------------------------------------------------
	def isLocalVariable(this):
		return this.variable.isLocalVariable()

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return this.variable.toTSQLVariable()

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return this.variable.toPLSQLVariable()
	
	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return this.variable.toDB2Variable()

	#---------------------------------------------------------------------------
	def __str__(this):
		return "VariableOperand["+this.variable.toTSQLVariable()+"]"

###############################################################################

class SpecialVariableOperand(Operand):
	VALID_NAMES = \
		{
			"IDENTITY"		: EXPRESSION_TYPE_NUMERIC,
			"ROWCOUNT"		: EXPRESSION_TYPE_NUMERIC,
			"LANGID"			: EXPRESSION_TYPE_NUMERIC,
			"FETCH_STATUS"	: EXPRESSION_TYPE_NUMERIC,
			"CURSOR_ROWS"	: EXPRESSION_TYPE_NUMERIC
		}

	#---------------------------------------------------------------------------
	def __init__(this, name):
		Operand.__init__(this)
		this.name = string.upper(name)

	#---------------------------------------------------------------------------
	def getType(this):
		return SpecialVariableOperand.VALID_NAMES[this.name]

	#---------------------------------------------------------------------------
	def getName(this):
		return this.name

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "@@"+this.name

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		if (this.name == "ROWCOUNT"):
			return "SQL%ROWCOUNT";

		if( this.name == "FETCH_STATUS"):
			return "vg_fetch_status"
			
		if (this.name == "IDENTITY"):
			raise Unimplemented(
				"@@IDENTITY support is unimplemented",
				"Defer to a platform specific FUNCTION and use @@IDENTITY on SQL Server, and a SEQUENCE on Oracle.")

		
		raise Unimplemented(
			"@@"+this.name+" is unsupported",
			"You'll have to do this one manually I'm afraid.")

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		if ( this.name == "FETCH_STATUS"):
			return "vg_fetch_status"
	
		if ( this.name == "ROWCOUNT"):
			return "vg_row_count"

		if ( this.name == "IDENTITY"):
			raise Unimplemented(	
				"@@"+this.name+" is unsupported",
				"It is recommended that you replace this with scope level identity by using SCOPE_IDENTITY(). Global identities don't play well with triggers (like the ones that Config Migrator and the Realtime Audit Trail use). But if your technical lead believes you require global identity and agrees to this then use PDF_GET_IDENTITY()")

		raise Unimplemented(	
			"@@"+this.name+" is unsupported",
			"You'll have to do this one manually I'm afraid.")

	#---------------------------------------------------------------------------
	def __str__(this):
		return "VariableOperand["+this.name+"]"

###############################################################################

class FunctionOperand(Operand):
	#
	# If the second element of the value is an int then it indicates the
	# argument number that determines the return type
	# the third element is the prefix for the function e.g dbo for udf functions
	#
	VALID_NAMES = \
		{
			"GETDATE"					: [0,EXPRESSION_TYPE_DATETIME,""],
			"ISNUMERIC"					: [1,EXPRESSION_TYPE_BOOLEAN,""],
			"FLOOR"						: [1,EXPRESSION_TYPE_NUMERIC,""],
			"CEILING"					: [1,EXPRESSION_TYPE_NUMERIC,""],
			"MIN"							: [1,0,""],
			"MAX"							: [1,0,""],
			"AVG"							: [1,EXPRESSION_TYPE_NUMERIC,""],
			"ABS"							: [1,EXPRESSION_TYPE_NUMERIC,""],
			"COUNT"						: [1,EXPRESSION_TYPE_NUMERIC,""],
			"CONVERT"					: [2,0,""],
			"CAST"						: [2,1,""],
			"ISNULL"						: [1,0,""],
			"SUBSTRING"					: [1,EXPRESSION_TYPE_STRING,""],
			"LOWER"						: [1,EXPRESSION_TYPE_STRING,""],
			"RTRIM"						: [1,EXPRESSION_TYPE_STRING,""],
			"LTRIM"						: [1,EXPRESSION_TYPE_STRING,""],
			"CHAR"						: [1,EXPRESSION_TYPE_STRING,""],
			"NCHAR"						: [1,EXPRESSION_TYPE_STRING, ""],
			"DATEPART"					: [2,EXPRESSION_TYPE_DATETIME,""],
			"DATEADD"					: [3,EXPRESSION_TYPE_DATETIME,""],
			"DATEDIFF"					: [3,EXPRESSION_TYPE_NUMERIC,""],
			"COALESCE"					: [1,0,""],
			"CHARINDEX"					: [2,EXPRESSION_TYPE_NUMERIC,""],
			"LEN"							: [1,EXPRESSION_TYPE_NUMERIC,""],
			"DATALENGTH"				: [1,EXPRESSION_TYPE_NUMERIC,""],
			"STUFF"						: [1,EXPRESSION_TYPE_STRING,""],
			"REPLACE"					: [3,EXPRESSION_TYPE_STRING,""],
			"POWER"						: [1,EXPRESSION_TYPE_NUMERIC,""],
			"EXISTS"						: [1,EXPRESSION_TYPE_BOOLEAN,""],
			"SUM"							: [1,EXPRESSION_TYPE_NUMERIC,""],
			"UPDATE"						: [1,EXPRESSION_TYPE_BOOLEAN,""],
			"UPPER"						: [1,EXPRESSION_TYPE_STRING,""],
			"PATINDEX"					: [2,EXPRESSION_TYPE_NUMERIC,""],
			"RAND"						: [0,EXPRESSION_TYPE_NUMERIC,""],
			"IS_MEMBER"					: [1,EXPRESSION_TYPE_NUMERIC,""],
			"SCOPE_IDENTITY"			: [0,EXPRESSION_TYPE_NUMERIC,""],
	
			# Our own functions
			"PDP_SLEEP"					: [1,EXPRESSION_TYPE_VOID,""],
			"PDF_TO_TIMESTAMP"		: [2,EXPRESSION_TYPE_DATETIME,"dbo."],
			"PDF_FROM_TIMESTAMP"		: [2,EXPRESSION_TYPE_STRING,"dbo."],
			"PDF_CHARINDEX"			: [2,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_SUBSTRING"			: [3,EXPRESSION_TYPE_STRING,"dbo."],
			"PDF_DATEPART"				: [2,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_DATEADD"				: [3,EXPRESSION_TYPE_DATETIME,"dbo."],
			"PDF_DATEDIFF"				: [3,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_ISNUMERIC"			: [1,EXPRESSION_TYPE_BOOLEAN,"dbo."],
			"PDF_TABLE_EXISTS"		: [1,EXPRESSION_TYPE_BOOLEAN,"dbo."],
			"PDF_FUNC_EXISTS"			: [1,EXPRESSION_TYPE_BOOLEAN,"dbo."],
			"PDF_PROC_EXISTS"			: [1,EXPRESSION_TYPE_BOOLEAN,"dbo."],
			"PDF_VIEW_EXISTS"			: [1,EXPRESSION_TYPE_BOOLEAN,"dbo."],
			"PDF_ROWS_EXIST"			: [1,EXPRESSION_TYPE_BOOLEAN,"dbo."],
			"PDF_TRIGGER_EXISTS"		: [1,EXPRESSION_TYPE_BOOLEAN,"dbo."],
			"PDF_DATE_PORTION"		: [1,EXPRESSION_TYPE_DATETIME,"dbo."],
			"PDF_TIME_PORTION"		: [1,EXPRESSION_TYPE_DATETIME,"dbo."],
			#"PDF_AND"					: [2,EXPRESSSION_TYPE_NUMERIC,"dbo."],
			#"PDF_OR"					: [2,EXPRESSSION_TYPE_NUMERIC,"dbo."],
			#"PDF_XOR"					: [2,EXPRESSSION_TYPE_NUMERIC,"dbo."],
			"PDF_PATINDEX"				: [2,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_FIRST_WEEK_DAY"		: [0,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_COLUMN_EXISTS"		: [2,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_CONSTR_EXISTS"		: [2,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_CURRENT_SCHEMA"		: [0,EXPRESSION_TYPE_STRING,"dbo."],
			"PDF_GET_IDENTITY"		: [1,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_PRIV_EXISTS"			: [1,EXPRESSION_TYPE_BOOLEAN,"dbo."],
			"PDF_BIN_TO_HEX"			: [1,EXPRESSION_TYPE_STRING,"dbo."],
			"PDF_REPLACE"				: [3,EXPRESSION_TYPE_STRING,"dbo."],
			"PDF_IS_MEMBER"			: [1,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_IS_APP_USER"			: [0,EXPRESSION_TYPE_NUMERIC,"dbo."],
			"PDF_IS_ADMIN"				: [0,EXPRESSION_TYPE_NUMERIC,"dbo."],
		}

	#
	# Mappings for functions where no parameter adjustments are required
	#
	DIRECT_MAPPINGS_TO_ORACLE = \
		{
			# Our own defined functions
			"PDF_ISNUMERIC"		: "PDF_ISNUMERIC",
			"PDP_SLEEP"				: "PDP_SLEEP",
			"PDF_TO_TIMESTAMP"	: "PDF_TO_TIMESTAMP",
			"PDF_FROM_TIMESTAMP"	: "PDF_FROM_TIMESTAMP",
			"PDF_CHARINDEX"		: "PDF_CHARINDEX",
			"PDF_SUBSTRING"		: "PDF_SUBSTRING",
			"PDF_PATINDEX"			: "PDF_PATINDEX",
			"PDF_DATEPART"			: "PDF_DATEPART",
			"PDF_DATEADD"			: "PDF_DATEADD",
			"PDF_DATEDIFF" 		: "PDF_DATEDIFF",
			"PDF_TABLE_EXISTS"	: "PDF_TABLE_EXISTS",		
			"PDF_FUNC_EXISTS"		: "PDF_FUNC_EXISTS",		
			"PDF_PROC_EXISTS"		: "PDF_PROC_EXISTS",		
			"PDF_VIEW_EXISTS"		: "PDF_VIEW_EXISTS",		
			"PDF_ROWS_EXIST"		: "PDF_ROWS_EXIST",
			"PDF_TRIGGER_EXISTS"	: "PDF_TRIGGER_EXISTS",
			"PDF_DATE_PORTION"	: "PDF_DATE_PORTION",
			"PDF_TIME_PORTION"	: "PDF_TIME_PORTION",
			"PDF_FIRST_WEEK_DAY" : "PDF_FIRST_WEEK_DAY",
			"PDF_COLUMN_EXISTS"	: "PDF_COLUMN_EXISTS",
			"PDF_CONSTR_EXISTS"	: "PDF_CONSTR_EXISTS",
			"PDF_CURRENT_SCHEMA"	: "PDF_CURRENT_SCHEMA",
			"PDF_GET_IDENTITY"	: "PDF_GET_IDENTITY",
			"PDF_PRIV_EXISTS"		: "PDF_PRIV_EXISTS",
			"PDF_BIN_TO_HEX"		: "PDF_BIN_TO_HEX",
			"PDF_REPLACE"			: "PDF_REPLACE",
			"PDF_IS_MEMBER"		: "PDF_IS_MEMBER",
			#"PDF_AND"				: "PDF_AND",
			#"PDF_OR"				: "PDF_OR",
			#"PDF_XOR"				: "PDF_XOR",
	
			# Unchanged
			"ABS"						: "ABS",
			"AVG"						: "AVG",
			"MIN"						: "MIN",
			"MAX"						: "MAX",
			"POWER"					: "POWER",
			"COUNT"					: "COUNT",
			"SUM"						: "SUM",
			"EXISTS"					: "EXISTS",
			"CAST"					: "CAST",
			"FLOOR"					: "FLOOR",
			"LOWER"					: "LOWER",
			"UPPER"					: "UPPER",
			"RTRIM"					: "RTRIM",
			"LTRIM"					: "LTRIM",

			# Changed
			"COALESCE"				: "NVL",
			"CEILING"				: "CEIL",
			"LEN"						: "LENGTH",
			"DATALENGTH"			: "LENGTH",
			"ISNULL"					: "NVL",
			"CHAR"					: "CHR",
			"NCHAR"					: "NCHR",
			
			# We could do some extra checking here. If the offset parameter evaluates to 0 then
			# we may get different results on the two platforms.
			#"SUBSTRING"				: "SUBSTR"
		}

	DIRECT_MAPPINGS_TO_DB2 = \
		{
			# Our own defined functions
			"PDF_ISNUMERIC"		: "PDF_ISNUMERIC",
			"PDP_SLEEP"				: "PDP_SLEEP",
			"PDF_TO_TIMESTAMP"	: "PDF_TO_TIMESTAMP",
			"PDF_FROM_TIMESTAMP"	: "PDF_FROM_TIMESTAMP",
			"PDF_CHARINDEX"		: "PDF_CHARINDEX",
			"PDF_PATINDEX"			: "PDF_PATINDEX",
			"PDF_SUBSTRING"		: "PDF_SUBSTRING",
			"PDF_DATEPART"			: "PDF_DATEPART",
			"PDF_DATEADD"			: "PDF_DATEADD",
			"PDF_DATEDIFF"			: "PDF_DATEDIFF",
			"PDF_TABLE_EXISTS"	: "PDF_TABLE_EXISTS",		
			"PDF_FUNC_EXISTS"		: "PDF_FUNC_EXISTS",		
			"PDF_PROC_EXISTS"		: "PDF_PROC_EXISTS",		
			"PDF_VIEW_EXISTS"		: "PDF_VIEW_EXISTS",		
			"PDF_ROWS_EXIST"		: "PDF_ROWS_EXIST",
			"PDF_TRIGGER_EXISTS"	: "PDF_TRIGGER_EXISTS",
			"PDF_DATE_PORTION"	: "PDF_DATE_PORTION",
			"PDF_TIME_PORTION"	: "PDF_TIME_PORTION",
			"PDF_FIRST_WEEK_DAY" : "PDF_FIRST_WEEK_DAY",
			"PDF_COLUMN_EXISTS"	: "PDF_COLUMN_EXISTS",
			"PDF_CONSTR_EXISTS"	: "PDF_CONSTR_EXISTS",
			"PDF_CURRENT_SCHEMA"	: "PDF_CURRENT_SCHEMA",
			"PDF_PRIV_EXISTS"		: "PDF_PRIV_EXISTS",
			"PDF_BIN_TO_HEX"		: "PDF_BIN_TO_HEX",
			"PDF_REPLACE"			: "PDF_REPLACE",
			"PDF_IS_MEMBER"		: "PDF_IS_MEMBER",
			"PDF_IS_APP_USER"		: "PDF_IS_APP_USER",
			"PDF_IS_ADMIN"			: "PDF_IS_ADMIN",
			#"PDF_AND"				: "PDF_AND",
			#"PDF_OR"				: "PDF_OR",
			#"PDF_XOR"				: "PDF_XOR",
		
			# Unchanged
			"ABS"						: "ABS",
			"AVG"						: "AVG",
			"MIN"						: "MIN",
			"MAX"						: "MAX",
			"POWER"					: "POWER",
			"COUNT"					: "COUNT",
			"SUM"						: "SUM",
			"EXISTS"					: "EXISTS",
			"COALESCE"				: "COALESCE",
			"CAST"					: "CAST",
			"FLOOR"					: "FLOOR",
			"LOWER"					: "LOWER",
			"UPPER"					: "UPPER",
			"RTRIM"					: "RTRIM",
			"LTRIM"					: "LTRIM",
			"CEILING"				: "CEILING",
			"RAND"					: "RAND",

			# Changed
			#"LEN"					: "LENGTH", substituted with length(rtrim(s))
			"DATALENGTH"			: "LENGTH",
			"ISNULL"					: "COALESCE",
			"CHAR"					: "CHR",
			"NCHAR"					: "CHR",
			#"CHARINDEX"			: "LOCATE",  PDF_CHARINDEX
			#"STUFF"					: "INSERT", use REPLACE 
	
			# We could do some extra checking here.
			# double byte values, and relegation/promotion 
			#"SUBSTRING"				: "SUBSTR" PDF_SUBSTRING
		}

	#
	# Maps the numeric style value to the format specifier string for
	# converting strings to datetimes.
	# Key is the style value, value is the ORACLE date format specifier
	#
	SUPPORTED_DATETIME_STYLES = \
		{
			2		: "YY-MM-DD",
			102	: "YYYY-MM-DD",
			8		: "HH24:MI:SS",
			108	: "HH24:MI:SS",
			12		: "YYMMDD",
			112	: "YYYYMMDD",
			13		: "DD MON YY HH24:MI:SS:FF3",
			113	: "DD MON YYYY HH24:MI:SS:FF3",
			14		: "HH24:MI:SS",
			114	: "HH24:MI:SS",
			20		: "YYYY-MM-DD HH24:MI:SS",
			120	: "YYYY-MM-DD HH24:MI:SS",
			21		: "YYYY-MM-DD HH24:MI:SS.FF3",
			121	: "YYYY-MM-DD HH24:MI:SS.FF3"
		}

	DATEPART_FORMATS = \
		{
			"YY"				: "YYYY",
			"YYYY"			: "YYYY",
			"YEAR"			: "YYYY",
			"M"				: "MM",
			"MM"				: "MM",
			"MONTH"			: "MM",
			"WEEKDAY"		: "D",
			"D"				: "DD",
			"DD"				: "DD",
			"DAY"				: "DD",
			"HH"				: "HH24",
			"HOUR"			: "HH24",
			"N"				: "MI",
			"MI"				: "MI",
			"MINUTE"			: "MI",
			"S"				: "SS",
			"SS"				: "SS",
			"SECOND"			: "SS",
			"MILLISECOND"  : "SS.FF3",
			"MS"				: "SS.FF3"
		}
	
	#
	# Mappings for recommended replacement functions. These are not always
	# direct replacements but often they're enough to get the code working in
	# a portable manner.
	#
	REPLACEMENTS = \
		{
			"REPLACE"		: "PDF_REPLACE",
			"STUFF"			: "PDF_REPLACE",
			"CHARINDEX"    : "PDF_CHARINDEX",
			"SUBSTRING"		: "PDF_SUBSTRING",
			"PATINDEX"		: "PDF_PATINDEX",
			"DATEPART"		: "PDF_DATEPART",
			"DATEADD"		: "PDF_DATEADD",
			"DATEDIFF"		: "PDF_DATEDIFF",
			"ISNUMERIC"		: "PDF_ISNUMERIC",
			"IS_MEMBER"		: "PDF_IS_MEMBER"
		}
	
	#
	# Functions that support the DISTINCT argument
	#
	SUPPORTS_DISTINCT = \
		[
			"AVG",
			"SUM",
			"COUNT"
		]

	#---------------------------------------------------------------------------
	def __init__(this, fn_name):
		Operand.__init__(this)
		this.fn_name = string.upper(fn_name)
		this.fn_min_args = FunctionOperand.VALID_NAMES[this.fn_name][0]
		this.fn_type = FunctionOperand.VALID_NAMES[this.fn_name][1]
		this.fn_prefix = FunctionOperand.VALID_NAMES[this.fn_name][2]
		this.fn_arg_list = None

	#---------------------------------------------------------------------------
	def setArgList(this, arg_list):
		this.fn_arg_list = arg_list
		if (this.fn_name == "CAST"):
			this.fn_arg_list.setSeparator(" AS ")
			
		if (not this.supportsDistinct() and arg_list.getLength() > 0 and arg_list.getOperandAt(0).isLiteralValue("DISTINCT")):
			raise "Attempting to use a DISTINCT clause in function "+this.fn_name+\
				".  This function does not support DISTINCT"

	#---------------------------------------------------------------------------
	def getName(this):
		return this.fn_name

	#---------------------------------------------------------------------------
	def getMinArgCount(this):
		return this.fn_min_args

	#---------------------------------------------------------------------------
	def getType(this):
		if (type(this.fn_type) == types.IntType):
			return this.fn_arg_list.getOperandAt(this.fn_type).getType()
		return this.fn_type

	#---------------------------------------------------------------------------
	def isExistsTest(this):
		if (this.fn_name == "EXISTS"):
			return 1
		return 0
		
	#---------------------------------------------------------------------------
	def supportsDistinct(this):
		return this.fn_name in FunctionOperand.SUPPORTS_DISTINCT

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		if (this.fn_name == "PDF_GET_IDENTITY"):
			return "@@IDENTITY"

		return this.fn_prefix + this.fn_name+"("+this.fn_arg_list.toTSQLString()+")"

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		l_fn_name = this.fn_name
		l_arg_list = this.fn_arg_list
		
		#NB: This is done in two different places. One for casts, and one for Converts.
		size_render = 0

		args = []
		for idx in range(0,this.fn_arg_list.getLength()):
			arg = this.fn_arg_list.getOperandAt(idx)

			#Functions must always render the Size.
			if (isinstance(arg.getRoot(), FunctionOperand)):
					size_render = size_render + 1

			#Literals must always render the Size.
			if (isinstance(arg.getRoot(), LiteralOperand)):
					size_render = size_render + 1
						
			if (isinstance(arg.getRoot(), DataTypeOperand)):
				if (size_render > 0):
					arg.getRoot().setRenderSize(True)
				#Default Case - don't render the size
				else:
					arg.getRoot().setRenderSize(False)
				
				#Never Render the size for Numeric
				if (arg.getRoot().isNumericType()):
					arg.getRoot().setRenderSize(False)

			args.append(this.fn_arg_list.getOperandAt(idx))

		(prefix,suffix) = ("","")

		if (this.fn_arg_list.getLength() == 0):
			(l_bracket,r_bracket) = ("","")
		else:
			(l_bracket,r_bracket) = ("(",")")
		
		if (this.fn_name == "CONVERT"):
			if (this.fn_arg_list.getOperandAt(0).getType() == EXPRESSION_TYPE_DATETIME):
				#
				# VARCHAR to DATETIME conversion
				#
				if (this.fn_arg_list.getLength() < 3):
					raise InsufficientInfo("To translate CONVERT with a DATE, TIME or DATETIME target I need a style specifier: "+this.toTSQLString())
				style = None
				try:
					style = int(this.fn_arg_list.getOperandAt(2).toPLSQLString())
					format_str = FunctionOperand.SUPPORTED_DATETIME_STYLES[style]
				except ValueError:
					raise InsufficientInfo("CONVERT's style parameter must be an integer")
				except KeyError:
					raise InsufficientInfo("Unsupported style for CONVERT for DATETIME targets: "+str(style))
				l_fn_name = "PDF_TO_TIMESTAMP"
				l_arg_list = OperandList((args[1],this.fn_arg_list.getOperandAt(2)))
			elif (this.fn_arg_list.getOperandAt(1).getType() == EXPRESSION_TYPE_DATETIME):
				#
				# DATETIME to VARCHAR conversion
				#
				if (this.fn_arg_list.getLength() < 3):
					raise InsufficientInfo("To translate CONVERT with a DATE, TIME or DATETIME source I need a style specifier: "+this.toTSQLString())
				style = None
				try:
					style = int(this.fn_arg_list.getOperandAt(2).toPLSQLString())
					format_str = FunctionOperand.SUPPORTED_DATETIME_STYLES[style]
				except ValueError:
					raise InsufficientInfo("CONVERT's style parameter must be an integer: "+this.toTSQLString())
				except KeyError:
					raise InsufficientInfo("Unsupported style for CONVERT for DATETIME targets: "+str(style))
				l_fn_name = "PDF_FROM_TIMESTAMP"
				l_arg_list = OperandList((args[1], this.fn_arg_list.getOperandAt(2)))
			elif (this.fn_arg_list.getLength() > 2):
				#
				# CONVERT with a style specifier involving non-datetime conversion (monetary conversion).
				# At the moment, we don't support this.
				#
		
				var = this.fn_arg_list.getOperandAt(1).toTSQLString()
				if (var[0] == '@'):
					raise Unimplemented(
						"CONVERT for monetary values: "+this.toTSQLString(),
						"You'll need to convert these manually I'm afraid.")

				#if not a variable then we assume are dealing with a column from a table
				try:
					style = int(this.fn_arg_list.getOperandAt(2).toPLSQLString())
					format_str = FunctionOperand.SUPPORTED_DATETIME_STYLES[style]
					l_fn_name = "PDF_FROM_TIMESTAMP"
					l_arg_list = OperandList((args[1], this.fn_arg_list.getOperandAt(2)))
				except ValueError:
					raise InsufficientInfo("CONVERT's style parameter must be an integer: "+this.toTSQLString())
				except KeyError:
					raise InsufficientInfo("Unsupported style for CONVERT for DATETIME targets: "+str(style))

			else:
				# CONVERT with no style, recast as CAST(arg[1] AS arg[0])
				args.reverse()
				l_fn_name = "CAST"
				l_arg_list = OperandList(args)
				l_arg_list.setSeparator(" AS ")	

    			size_render = 0

    			args = []
    			for idx in range(0, l_arg_list.getLength()):
					arg = l_arg_list.getOperandAt(idx)				

					if (isinstance(arg.getRoot(), FunctionOperand)):
						size_render = size_render + 1

					if (isinstance(arg.getRoot(), LiteralOperand)):
							size_render = size_render + 1
					
					if (isinstance(arg.getRoot(), DataTypeOperand)):
						if (size_render > 0):
							arg.getRoot().setRenderSize(True)
						else:
							arg.getRoot().setRenderSize(False)
						
						#Never Render the size for Numeric
						if (arg.getRoot().isNumericType()):
							arg.getRoot().setRenderSize(False)
				
							
		elif (this.fn_name == "GETDATE"):
			l_fn_name = "SYSTIMESTAMP"
			(l_bracket,r_bracket) = ("","")
	#	elif (this.fn_name == "CHARINDEX"):
			# We could do some extra checking here. If the start_location parameter evaluates to 0
			# or is negative then we will get different results on the two platforms.
	#		l_fn_name = "INSTR"
	#		(args[0], args[1]) = (args[1], args[0])
	#		l_arg_list = OperandList(args)
		elif ( this.fn_name == "PDP_SLEEP" ):
			l_fn_name = "EXECUTE PDP_SLEEP"
		elif ( this.fn_name == "RAND"):
			l_fn_name = "ABS(DBMS_RANDOM.RANDOM"
			suffix = ")/10000000000"
		else:
			try:
				l_fn_name = FunctionOperand.DIRECT_MAPPINGS_TO_ORACLE[this.fn_name]
			except KeyError:
				try:
					replace_with = FunctionOperand.REPLACEMENTS[this.fn_name]
					raise Unimplemented("Function '"+this.fn_name+"'","Consider basing your implementation on '"+replace_with+"' instead")
				except KeyError:
					raise Unimplemented("Function '"+this.fn_name+"'","You're on your own bub")

		return prefix+l_fn_name+l_bracket+l_arg_list.toPLSQLString()+r_bracket+suffix

	#---------------------------------------------------------------------------
	def getDB2CastHexLiteral(this, arg0, arg1):	
		s = "CAST(x'" 
  		s = s + arg0.toTSQLString()[2:]+"' AS "
  		s = s + arg1.toDB2String() + ")"

  		return s
	#---------------------------------------------------------------------------
	def getDB2CastNumericToString(this,arg0, arg1):
		if (arg0.toDB2String() == 'NULL'):	
			s = "CAST(NULL AS "
		elif (arg0.getType() == EXPRESSION_TYPE_STRING):
			s = "CAST(RTRIM(CAST("
			s = s + arg0.toDB2String() + " AS " + arg1.toDB2String() + ")) AS "
		else:
			s = "CAST(RTRIM(CHAR("
			s = s + arg0.toDB2String() + ")) AS "

		s = s + arg1.toDB2String() + ")"
		return s

	#---------------------------------------------------------------------------
	def getDB2CastStringToNumeric(this, arg0, arg1):	
		s = "CAST(CHAR(" 
  		s = s + arg0.toDB2String() + ") AS "
  		s = s + arg1.toDB2String() + ")"
  		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		l_fn_name = this.fn_name
		l_arg_list = this.fn_arg_list
		args = []
		for idx in range(0,this.fn_arg_list.getLength()):
			args.append(this.fn_arg_list.getOperandAt(idx))

		(prefix,suffix) = ("","")
		
		# Setup the function parenthesis. The parenthesis for the exists test are
		# left blank as an exist statement will always make use of a SELECT 
		# statement which is rendered with parenthesis already. DB2400 does not
		# support double parenthesis so this is a problem.
		if (this.isExistsTest()):
			(l_bracket,r_bracket) = ("","")
		else:
			(l_bracket,r_bracket) = ("(",")")
	
		if( this.fn_name == "LEN" ):
			l_fn_name = "LENGTH(RTRIM"
			suffix = ")" 
		elif( this.fn_name == "PDP_SLEEP" ):
			l_fn_name = "CALL PDP_SLEEP"
		elif (this.fn_name == "CONVERT"):
			if (this.fn_arg_list.getOperandAt(0).getType() == EXPRESSION_TYPE_DATETIME):
				#
				# VARCHAR to DATETIME conversion
				#
				if (this.fn_arg_list.getLength() < 3):
					raise InsufficientInfo("To translate CONVERT with a DATE, TIME or DATETIME target I need a style specifier: "+this.toTSQLString())
				style = None
				try:
					style = int(this.fn_arg_list.getOperandAt(2).toDB2String())
					format_str = FunctionOperand.SUPPORTED_DATETIME_STYLES[style]
				except ValueError:
					raise InsufficientInfo("CONVERT's style parameter must be an integer")
				except KeyError:
					raise InsufficientInfo("Unsupported style for CONVERT for DATETIME targets: "+str(style))
				l_fn_name = "PDF_TO_TIMESTAMP"
				l_arg_list = OperandList((args[1],this.fn_arg_list.getOperandAt(2)))
			elif (this.fn_arg_list.getOperandAt(1).getType() == EXPRESSION_TYPE_DATETIME):
				#
				# DATETIME to VARCHAR conversion
				#
				if (this.fn_arg_list.getLength() < 3):
					raise InsufficientInfo("To translate CONVERT with a DATE, TIME or DATETIME source I need a style specifier: "+this.toTSQLString())
				style = None
				try:
					style = int(this.fn_arg_list.getOperandAt(2).toDB2String())
					format_str = FunctionOperand.SUPPORTED_DATETIME_STYLES[style]
				except ValueError:
					raise InsufficientInfo("CONVERT's style parameter must be an integer: "+this.toTSQLString())
				except KeyError:
					raise InsufficientInfo("Unsupported style for CONVERT for DATETIME targets: "+str(style))
				l_fn_name = "PDF_FROM_TIMESTAMP"
				l_arg_list = OperandList((args[1], this.fn_arg_list.getOperandAt(2)))
				
				#
				# If the length of the returned character representation of the DATETIME
				# object is longer that the maximum size of the result variable,
				# wrap the conversion in a SUBSTRING which only includes the left-most
				# characters. Note that the SUBSTRING function indexes its first character
				# at 1.
				#
				if (this.fn_arg_list.getOperandAt(0).getType() == EXPRESSION_TYPE_STRING):
					l_arg_len = this.fn_arg_list.getOperandAt(0).getRoot().getTSQLTypeSize()[0]
					if (l_arg_len < len(format_str)):
						(prefix, suffix) = ("PDF_SUBSTRING(", ", 1, " + str(l_arg_len) + ")")
			elif (this.fn_arg_list.getLength() > 2):
				#
				# CONVERT with a style specifier involving non-datetime conversion (monetary conversion).
				# At the moment, we don't support this.
				#
				var = this.fn_arg_list.getOperandAt(1).toTSQLString()
				if (var[0] == '@'):
					raise Unimplemented(
						"CONVERT for monetary values: "+this.toTSQLString(),
						"You'll need to convert these manually I'm afraid.")

				#if not a variable then we assume are dealing with a column from a table
				try:
					style = int(this.fn_arg_list.getOperandAt(2).toDB2String())
					format_str = FunctionOperand.SUPPORTED_DATETIME_STYLES[style]
					l_fn_name = "PDF_FROM_TIMESTAMP"
					l_arg_list = OperandList((args[1], this.fn_arg_list.getOperandAt(2)))
				except ValueError:
					raise InsufficientInfo("CONVERT's style parameter must be an integer: "+this.toTSQLString())
				except KeyError:
					raise InsufficientInfo("Unsupported style for CONVERT for DATETIME targets: "+str(style))
			else:
				# CONVERT with no style, recast as CAST(arg[1] AS arg[0])

				arg0 = this.fn_arg_list.getOperandAt(0)
				arg1 = this.fn_arg_list.getOperandAt(1)
				# CONVERT(STRING,VALUE) = CAST( RTRIM(CHAR(VALUE)) AS STRING)
		 		# we might not be able to determine the type of arg0 (e.g. a column specified in a table).
		 		# The CAST should work for all strings
				if( arg0.getType() == EXPRESSION_TYPE_STRING ):
					#perhaps rename this function?
					return this.getDB2CastNumericToString(arg1,arg0)
							 
				# CONVERT(NUMERIC,STRING) = CAST( pd_char_to_numeric(STRING) AS NUMERIC)
				if( arg1.getType() == EXPRESSION_TYPE_STRING ) and \
				( arg0.getType() == EXPRESSION_TYPE_NUMERIC ): 	
					return this.getDB2CastStringToNumeric(arg1,arg0)

				args.reverse()
				l_fn_name = "CAST"
				l_arg_list = OperandList(args)
				l_arg_list.setSeparator(" AS ")
		elif (this.fn_name == "CAST"):
	 		arg0 = this.fn_arg_list.getOperandAt(0)
	 		arg1 = this.fn_arg_list.getOperandAt(1)

			# CAST(HEX Literal AS TYPE)
			val = arg0.toTSQLString()
			if ((len(val) > 2) and (val[0:2] == '0x')):
				return this.getDB2CastHexLiteral(arg0,arg1);

			# CAST(VALUE AS STRING) = CAST( RTRIM(CHAR(VALUE)) AS STRING)
	 		# we might not be able to determine the type of arg0 (e.g. a column specified in a table).
	 		# The CAST should work for all strings
	 		if	(arg1.getType() == EXPRESSION_TYPE_STRING):
	 			#perhaps rename this function?
	 			if (arg0.getType() != EXPRESSION_TYPE_NULL):
		 			return this.getDB2CastNumericToString(arg0,arg1)
				  
	 		# CAST(STRING AS NUMERIC) = CAST( pd_char_to_numeric(STRING) AS NUMERIC)
	 		if( arg0.getType() == EXPRESSION_TYPE_STRING ) and \
	 		( arg1.getType() == EXPRESSION_TYPE_NUMERIC ): 	
		 		return this.getDB2CastStringToNumeric(arg0,arg1)

	 		l_fn_name = "CAST"
	 		l_arg_list = OperandList(args)
	 		l_arg_list.setSeparator(" AS ")
		elif (this.fn_name == "GETDATE"):
			l_fn_name = "CURRENT TIMESTAMP"
			(l_bracket,r_bracket) = ("","")
		elif (this.fn_name == "PDF_GET_IDENTITY" or this.fn_name == "SCOPE_IDENTITY"):
			return "IDENTITY_VAL_LOCAL()"
		else:
			try:
				l_fn_name = FunctionOperand.DIRECT_MAPPINGS_TO_DB2[this.fn_name]
			except KeyError:
				try:
					replace_with = FunctionOperand.REPLACEMENTS[this.fn_name]
					raise Unimplemented("Function '"+this.fn_name+"'","Consider basing your implementation on '"+replace_with+"' instead")
				except KeyError:
					raise Unimplemented("Function '"+this.fn_name+"'","You're on your own bub")

		return prefix+l_fn_name+l_bracket+l_arg_list.toDB2String()+r_bracket+suffix

	#---------------------------------------------------------------------------
	def __str__(this):
		return "FunctionOperand["+this.fn_name+"]"

###############################################################################

class UserDefinedFunctionOperand(Operand):
	#---------------------------------------------------------------------------
	def __init__(this, fn):
		Operand.__init__(this)
		this.fn = fn
		this.fn_arg_list = None

	#---------------------------------------------------------------------------
	def getName(this):
		return this.fn.getName()

	#---------------------------------------------------------------------------
	def setArgList(this, arg_list):
		this.fn_arg_list = arg_list
		if (this.getName() == "CAST"):
			this.fn_arg_list.setSeparator(" AS ")

	#---------------------------------------------------------------------------
	def getMinArgCount(this):
		return len(this.fn.getParameters())
		
	#---------------------------------------------------------------------------
	def getType(this):
		return this.fn.getType()

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		args = ""
		if (this.fn_arg_list is not None):
			args = this.fn_arg_list.toTSQLString()
		return "dbo." + this.getName()+"("+args+")"

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		args = ""
		if (this.fn_arg_list is not None):
			args = this.fn_arg_list.toPLSQLString()
			return this.getName()+"("+args+")"
		else:
			return this.getName()
			

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		args = ""
		if (this.fn_arg_list is not None):
			args = this.fn_arg_list.toDB2String()
		return this.getName()+"("+args+")"

###############################################################################

class OperandList(Operand):
	#---------------------------------------------------------------------------
	def __init__(this, operand_list, bracket=0):
		Operand.__init__(this)
		this.operand_list = operand_list
		this.setSeparator(", ")
		this.bracket = bracket

	#---------------------------------------------------------------------------
	def setSeparator(this, sep):
		this.separator = sep

	#---------------------------------------------------------------------------
	def getOperandAt(this, index):
		return this.operand_list[index]

	#---------------------------------------------------------------------------
	def setOperandAt(this, index, operand):
		# We only allow callers to set out of range elements if it's
		# equivalent to an append
		if (len(this.operand_list) == index):
			this.operand_list.append(operand)
		else:
			this.operand_list[index] = operand

	#---------------------------------------------------------------------------
	def removeOperandAt(this, index):
		del this.operand_list[index]

	#---------------------------------------------------------------------------
	def getLength(this):
		return len(this.operand_list)

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		(l_bracket,r_bracket) = ("","")
		if (this.bracket == 1):
			(l_bracket,r_bracket) = ("(",")")
		count = len(this.operand_list)

		nl = ""
		s = ""
		for operand in this.operand_list:
			s = s + nl + operand.toTSQLString()
			count = count - 1
			if count > 0:
				s = s + this.separator
		return nl + l_bracket + s + nl + r_bracket

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		(l_bracket,r_bracket) = ("","")
		if (this.bracket == 1):
			(l_bracket,r_bracket) = ("(",")")
		count = len(this.operand_list)
		
		nl = ""
		s = ""
		for operand in this.operand_list:
			s = s + nl + operand.toPLSQLString()
			count = count - 1
			if count > 0:
				s = s + this.separator
		return nl + l_bracket + s + nl + r_bracket

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		(l_bracket,r_bracket) = ("","")
		if (this.bracket == 1):
			(l_bracket,r_bracket) = ("(",")")
		count = len(this.operand_list)

		nl = ""
		s = ""
		for operand in this.operand_list:
			s = s + nl + operand.toDB2String()
			count = count - 1
			if count > 0:
				s = s + this.separator
		return nl + l_bracket + s + nl + r_bracket

###############################################################################

class DataTypeOperand(Operand):
	#
	# Data type synonyms
	#
	TSQL_SYNONYMS = \
		{
			"INT"			: "INTEGER"
		}

	#
	# This might be a bit simplistic.
	# Value is (PLSQL type,size). If size is None then
	# the size of the original is preserved.
	#
	# Last entry in value is 'appropriate' default for non-nullable variable
	#
	# This table does not cater for TIMESTAMP columns. To retain
	# their semantics a trigger must be created on the column to
	# 'bump' the value using a sequence (as for an IDENTITY column)
	#
	TSQL_PLSQL_TYPE_MAP = \
		{
			"SYSNAME"			: ("NVARCHAR",		[128],	"' '"),
			"NCHAR"				: ("NCHAR",			None,		"' '"),
			"NVARCHAR"			: ("NVARCHAR2",	None,		"' '"),
			"CHAR"				: ("CHAR",			None,		"' '"),
			"VARCHARMAX"		: ("CLOB",			None,		"' '"),
			"VARCHAR"			: ("VARCHAR2",		None,		"' '"),
			"TEXT"				: ("CLOB",			None,		"' '"),
			"IMAGE"				: ("BLOB",			None,		None),
			"BINARY"				: ("RAW",			None,		None),
			"VARBINARY"			: ("RAW",			None,		None),
			"NUMERIC"			: ("NUMBER",		None,		"0"),
			"DECIMAL"			: ("NUMBER",		None,		"0"),
			"TINYINT"			: ("NUMBER", 		[3,0],	"0"),
			"SMALLINT"			: ("NUMBER", 		[6,0],	"0"),
			"INTEGER"			: ("NUMBER", 		[10,0],	"0"),
			"BIGINT"				: ("NUMBER", 		[19,0],	"0"),
			"REAL"				: ("FLOAT", 		None,		"0"),
			"FLOAT"				: ("FLOAT", 		None,		"0"),
			"BIT"					: ("NUMBER", 		[1,0],	"0"),
			"SMALLMONEY"		: ("NUMBER",		[10,4],	"0"),
			"MONEY"				: ("NUMBER",		[19,4],	None),
			"SMALLDATETIME"	: ("DATE",			None,		None),
			"DATETIME"			: ("TIMESTAMP",	None,		None)
		}

		
	# This might be a bit simplistic.
	# Value is (DB2 type,size,default). If size is None then
	# the size of the original is preserved.
	#
	# Last entry in value is 'appropriate' default for non-nullable variable
	#
	# taken from Data Type Conversion in IBM MTK
	TSQL_DB2_TYPE_MAP = \
		{
			"SYSNAME"			: ("VARCHAR",		[128],	"' '"),
			"NCHAR"				: ("GRAPHIC",		None,		"' '"),
			"NVARCHAR"			: ("VARGRAPHIC",	None,		"' '"),
			"CHAR"				: ("CHAR",			None,		"' '"),
			"VARCHAR"			: ("VARCHAR",		None,		"' '"),
			"VARCHARMAX"		: ("CLOB",			[1048576, 2000],		"' '"),
			"TEXT"				: ("CLOB",			[1048576],	"' '"),
			"IMAGE"				: ("BLOB",			[1048576],		None),
			# FOR BIT DATA is prepended in the toDB2String method when BINARY and
			# VARBINARY datatypes are converted
			"BINARY"				: ("CHARACTER",	None,		None), 
			"VARBINARY"			: ("VARCHAR",		None,		None),
			"NUMERIC"			: ("DECIMAL",		None,		"0"),
			"DECIMAL"			: ("DECIMAL",		None,		"0"),
			"TINYINT"			: ("SMALLINT", 	None,		"0"),
			"SMALLINT"			: ("SMALLINT", 	None,		"0"),
			"INTEGER"			: ("INTEGER", 		None,		"0"),
			"BIGINT"				: ("BIGINT", 		None,		"0"),
			"REAL"				: ("REAL",			None,		"0"),
			"FLOAT"				: ("DOUBLE", 		None,		"0"),
			"BIT"					: ("SMALLINT",		None,		"0"),
			"SMALLMONEY"		: ("DECIMAL",		[10,4],	"0"),
			"MONEY"				: ("DECIMAL",		[19,4],	None),
			"SMALLDATETIME"	: ("TIMESTAMP",	None,		None),
			"DATETIME"			: ("TIMESTAMP",	None,		None)
		}
	#---------------------------------------------------------------------------
	def __init__(this, type, size=None):
		Operand.__init__(this)
		this.type = string.upper(type)
		if (DataTypeOperand.TSQL_SYNONYMS.has_key(this.type)):
			this.type = DataTypeOperand.TSQL_SYNONYMS[this.type]
		this.size = size
		this.render_size = 1

		if (not DataTypeOperand.TSQL_PLSQL_TYPE_MAP.has_key(this.type)):
			raise InvalidType(this.type)		

	#---------------------------------------------------------------------------
	def setRenderSize(this, render_size):
		this.render_size = render_size

	#---------------------------------------------------------------------------
	def getTSQLType(this):
		return this.type

	#---------------------------------------------------------------------------
	def getVariableSizedAlternative(this):
		if (this.type == "CHAR"):
			return "VARCHAR"
		if (this.type == "NCHAR"):
			return "NVARCHAR"
		if (this.type == "BINARY"):
			return "VARBINARY"
		return None
		
	#---------------------------------------------------------------------------
	def getTSQLTypeSize(this):
		return this.size

	#---------------------------------------------------------------------------
	def setTSQLTypeSize(this, size):
		this.size = size
		
	#---------------------------------------------------------------------------
	def getType(this):
		return DATA_TYPE_EXPRESSION_TYPE_MAP[this.type]

	#---------------------------------------------------------------------------
	def getAppropriateDefaultPLSQL(this):
		return DataTypeOperand.TSQL_PLSQL_TYPE_MAP[this.type][2]

	#---------------------------------------------------------------------------
	def getAppropriateDefaultDB2(this):
		return DataTypeOperand.TSQL_DB2_TYPE_MAP[this.type][2]

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = this.type
		
		# For SQL Server, VARCHAR(MAX) has no specific size parameters
		if (s == DATA_TYPE_VARCHARMAX):
			return "VARCHAR(MAX)"
		
		if (this.size is not None):
			s = s + "(" + str(this.size[0])
			for entry in this.size[1:]:
				s = s + ", " + str(entry)
			s = s + ")"
		return s

	#---------------------------------------------------------------------------
	def toPLSQLTypeString(this):
		return DataTypeOperand.TSQL_PLSQL_TYPE_MAP[this.type][0]

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		(new_type, new_size, app_def) = DataTypeOperand.TSQL_PLSQL_TYPE_MAP[this.type]

		s = new_type
		if (this.render_size != 0):
			# map the same size
			if (new_size is None):
				new_size = this.size
			# append to the result
			if (new_size is not None):
				s = s + "(" + str(new_size[0])
				for entry in new_size[1:]:
					s = s + ", " + str(entry)
				s = s + ")"
		return s

	#---------------------------------------------------------------------------
	def toDB2TypeString(this):
		return DataTypeOperand.TSQL_DB2_TYPE_MAP[this.type][0]

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		(new_type, new_size, app_def) = DataTypeOperand.TSQL_DB2_TYPE_MAP[this.type]
		
		s = new_type
		
		# For DB2, VARCHAR(MAX) (or rather CLOB INLINE) requires a size/length
		# parameter which may have been specified otherwise use our default.
		# Data structure is [clob size, inline length] where clob size always
		# has default of 1048576 but inline length can be specified.
		if this.type == DATA_TYPE_VARCHARMAX:			
			clob_size = new_size[0]
			inline_size = new_size[1]
			if this.size is not None:
				inline_size = this.size[0]
			return s + "(" + str(clob_size) + ") INLINE LENGTH " + str(inline_size)
	
 		if (new_size is None):
	 		new_size = this.size
 		if (new_size is not None):
			s = s + "(" + str(new_size[0])
			for entry in new_size[1:]:
				s = s + ", " + str(entry)
			s = s + ")"
		if( this.type == "BINARY" or this.type == "VARBINARY"):
			s = s + " FOR BIT DATA"
		return s

	#---------------------------------------------------------------------------		
	def isNumericType(this):
		numeric_type_map = \
			[
			"BINARY",
			"NUMERIC",
			"DECIMAL",
			"TINYINT",
			"SMALLINT",
			"INTEGER",
			"BIGINT",
			"REAL",
			"FLOAT",
			"BIT",
			"SMALLMONEY",
			"MONEY",
			]
		try:
			if (numeric_type_map.index(this.getType()) > -1):
				return True
			else:
				return False
		except ValueError:
			return False

	#---------------------------------------------------------------------------
	def __str__(this):
		return "DataTypeOperand["+this.type+"]"
		
		

###############################################################################

class CaseOperand(Operand):
	#---------------------------------------------------------------------------
	def __init__(this):
		Operand.__init__(this)
		this.when_list = []
		this.else_expr = None

	#---------------------------------------------------------------------------
	def getType(this):
		(when, then) = this.when_list[0]
		if( then is None ):
			raise "No then clause for Case statement!"
		else:
			return then.getType()	

	#---------------------------------------------------------------------------
	def addWhenClause(this, when_expr, then_expr):
		this.when_list.append((when_expr, then_expr))

	#---------------------------------------------------------------------------
	def addElseClause(this, else_expr):
		this.else_expr = else_expr

###############################################################################

class SimpleCaseOperand(CaseOperand):
	#---------------------------------------------------------------------------
	def __init__(this, input_expr):
		CaseOperand.__init__(this)
		this.input_expr = input_expr

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "CASE "+this.input_expr.toTSQLString(tabcount)
		for (when_expr,then_expr) in this.when_list:
			w = "WHEN "+when_expr.toTSQLString(tabcount+1)
			t = "THEN "+then_expr.toTSQLString(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, w+" "+t)
		if (this.else_expr is not None):
			e = "ELSE " + this.else_expr.toTSQLString(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, e)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "END")
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = "CASE "+this.input_expr.toPLSQLString(tabcount)
		for (when_expr,then_expr) in this.when_list:
			w = "WHEN "+when_expr.toPLSQLString(tabcount+1)
			t = "THEN "+then_expr.toPLSQLString(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, w+" "+t)
		if (this.else_expr is not None):
			e = "ELSE "+this.else_expr.toPLSQLString(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, e)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "END")
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = "CASE "+this.input_expr.toDB2String(tabcount)
		for (when_expr,then_expr) in this.when_list:
			w = "WHEN "+when_expr.toDB2String(tabcount+1)
			t = "THEN "+then_expr.toDB2String(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, w+" "+t)
		if (this.else_expr is not None):
			e = "ELSE " + this.else_expr.toDB2String(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, e)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "END")
		return s

	#---------------------------------------------------------------------------
	def __str__(this):
		return "SimpleCaseOperand"

###############################################################################

class SearchedCaseOperand(CaseOperand):
	#---------------------------------------------------------------------------
	def __init__(this):
		CaseOperand.__init__(this)

	#---------------------------------------------------------------------------
	def getType(this):
		return EXPRESSION_TYPE_UNKNOWN

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		s = "CASE"
		for (when_cond,then_expr) in this.when_list:
			w = "WHEN "+when_cond.toTSQLString(tabcount+1)
			t = "THEN "+then_expr.toTSQLString(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, w+" "+t)
		if (this.else_expr is not None):
			e = "ELSE "+this.else_expr.toTSQLString(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, e)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "END")
		return s

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		s = "CASE"
		for (when_cond,then_expr) in this.when_list:
			w = "WHEN "+when_cond.toPLSQLString(tabcount+1)
			t = "THEN "+then_expr.toPLSQLString(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, w+" "+t)
		if (this.else_expr is not None):
			e = "ELSE "+this.else_expr.toPLSQLString(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, e)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "END")
		return s

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		s = "CASE"
		for (when_cond,then_expr) in this.when_list:
			w = "WHEN "+when_cond.toDB2String(tabcount+1)
			t = "THEN "+then_expr.toDB2String(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, w+" "+t)
		if (this.else_expr is not None):
			e = "ELSE "+this.else_expr.toDB2String(tabcount+1)
			s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, e)
		s = s + "\n" + TSQLParserTools.TabOut(tabcount+1, "END")
		return s

	#---------------------------------------------------------------------------
	def __str__(this):
		return "SearchedCaseOperand"
		
###############################################################################

class SelectOperand(Operand):
	#---------------------------------------------------------------------------
	def __init__(this, select_stmt):
		Operand.__init__(this)
		this.select_stmt = select_stmt

	#---------------------------------------------------------------------------
	def getType(this):
		return EXPRESSION_TYPE_UNKNOWN
	
	#---------------------------------------------------------------------------
	# Determine whether the select statement uses NOLOCK or HOLDLOCK.  
	def usesNonPortableTableHints(this):
		table_expr = this.select_stmt.getTableExpression()
		if(table_expr is not None):	  	
			if(table_expr.requiresNoLock() or table_expr.requiresHoldLock()):
				this.select_stmt.setArgumentToPredicate(True)	
				return True
		return False
	
	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=0):
		return "(" + this.select_stmt.toTSQLString(tabcount) + ")"

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=0):
		select_str = this.select_stmt.toPLSQLString(tabcount)
		select_str = TSQLParserTools.Crunch(string.split(select_str, "\n"))
		return "(" + string.strip(select_str[0:-1]) + ")" # Trim off the ';'

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=0):
		select_str = this.select_stmt.toDB2String(tabcount)
		select_str = TSQLParserTools.Crunch(string.split(select_str, "\n"))
		if select_str[-1] == ";":
			select_str = select_str[0:-1]
		return "(" + string.strip(select_str) + ")"

	#---------------------------------------------------------------------------
	def __str__(this):
		return "SelectOperand"

###############################################################################

class CurrentOfOperand(Operand):
	#---------------------------------------------------------------------------
	def __init__(this, cursor):
		Operand.__init__(this)
		this.cursor = cursor

	#---------------------------------------------------------------------------
	def getType(this):
		return EXPRESSION_TYPE_BOOLEAN

	#---------------------------------------------------------------------------
	def getCursor(this):
		return this.cursor

	#---------------------------------------------------------------------------
	def toTSQLString(this, tabcount=1):
		return "CURRENT OF "+this.cursor.getName()

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		return "CURRENT OF "+this.cursor.getName()

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		return "CURRENT OF "+this.cursor.getName()

	#---------------------------------------------------------------------------
	def __str__(this):
		return "CurrentOfOperand["+this.cursor.getName()+"]"

###############################################################################

class QualifiedObject:
	#---------------------------------------------------------------------------
	def __init__(this, schema, object_name):
		this.schema = schema
		this.object_name = object_name

	#---------------------------------------------------------------------------
	def getSchema(this):
		return this.schema

	#---------------------------------------------------------------------------
	def getObject(this):
		return this.object_name
	
	#---------------------------------------------------------------------------
	def toTSQLString(this):
		if (this.schema is None):
				return this.object_name
		return this.schema+".."+this.object_name

	#---------------------------------------------------------------------------
	def toPLSQLString(this, tabcount=1):
		if (this.schema is None):
				return this.object_name
		return this.schema+"."+this.object_name

	#---------------------------------------------------------------------------
	def toDB2String(this, tabcount=1):
		if (this.schema is None):
				return this.object_name
				
		if (this.schema == "${realtime.database.name}"):
			return "${realtime.schema.name}."+this.object_name
		else:
			return this.schema+"."+this.object_name

	#---------------------------------------------------------------------------
	def __str__(this):
		if (this.schema is None):
				return this.object_name
		return "QualifiedObject["+this.schema+", "+this.object_name+"]"

