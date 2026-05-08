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

import string,sys
import types
import traceback
import re
import Shell
import os
import glob

ID_TYPE_CURSOR			= "CURSOR"
ID_TYPE_FUNC			= "FUNC"
ID_TYPE_PROC 			= "PROC"
ID_TYPE_PROC_PARAM 	= "PROC PARAM"
ID_TYPE_LOCAL_VAR 	= "LOCAL VAR"
ID_TYPE_VIEW			= "VIEW"
ID_TYPE_TABLE			= "TABLE"
ID_TYPE_COLUMN			= "COLUMN"
ID_TYPE_CONSTRAINT	= "CONSTRAINT"
ID_TYPE_USERNAME		= "USERNAME"
ID_TYPE_COLUMN_ALIAS = "COLUMN ALIAS"

IDENTIFIER_LIMITS = \
	{
		ID_TYPE_CURSOR				: 18,
		ID_TYPE_FUNC				: 18,
		ID_TYPE_PROC				: 30,
		ID_TYPE_PROC_PARAM		: 27,		# Worst case we're going to prepend 3 chars (iv_)
		ID_TYPE_LOCAL_VAR			: 28,		# We're going to prepend v_
		ID_TYPE_TABLE				: 26,		# Worst case we're going to append 4 chars (_idt or _ids for an identity col)
		ID_TYPE_VIEW				: 30,
		ID_TYPE_CONSTRAINT		: 18,
		ID_TYPE_USERNAME			:  8,
		ID_TYPE_COLUMN				: 30,
		ID_TYPE_COLUMN_ALIAS		: 30
	}

ORACLE_RESERVED_WORDS = \
	[
		"ACCESS", "CHAR", "DEFAULT", "ADD", "CHECK", "DELETE", 
		"ALL", "CLUSTER", "DESC", "ALTER", "COLUMN", "DISTINCT", 
		"AND", "COMMENT", "DROP", "ANY", "COMPRESS", "ELSE", 
		"AS", "CONNECT", "EXCLUSIVE",
		"ASC", "CREATE", "EXISTS", "AUDIT", "CURRENT", "FILE", 
		"BETWEEN", "DATE", "FLOAT", "BY", "DECIMAL", "FOR", 
		"FROM", "NOT", "SET", "GRANT", "NOWAIT", "SHARE", 
		"GROUP", "NULL", "SIZE", "HAVING", "NUMBER", "SMALLINT", 
		"IDENTIFIED", "OF", "START", "IMMEDIATE", "OFFLINE", "SUCCESSFUL", 
		"IN", "ON", "SYNONYM", "INCREMENT", "ONLINE", "SYSDATE", 
		"INDEX", "OPTION", "TABLE", "INITIAL", "OR", "THEN", 
		"INSERT", "ORDER", "TO", "INTEGER", "PCTFREE", "TRIGGER", 
		"INTERSECT", "PRIOR", "UID", "INTO", "PRIVILEGES", "UNION", 
		"IS", "PUBLIC", "UNIQUE", "LEVEL", "RAW", "UPDATE", "LANGUAGE",
		"LIKE", "RENAME", "USER", "LOCK", "RESOURCE", "VALIDATE", 
		"LONG", "REVOKE", "VALUES", "MAXEXTENTS", "ROW", "VARCHAR", 
		"MINUS", "ROWID", "VARCHAR2", "MODE", "ROWNUM", "VIEW", 
		"MODIFY", "ROWS", "WHENEVER", "NOAUDIT", "SELECT", "WHERE", 
		"NOCOMPRESS", "SESSION", "WITH", "TASK",
	]

DB2_RESERVED_WORDS = \
	[
		  "ADD", "DISTINCT", "LOCALE", "RIGHT", 
		  "AFTER", "DO", "LOCATOR", "ROLLBACK", 
		  "ALIAS", "DOUBLE", "LOCATORS", "ROUTINE", 
		  "ALL", "DROP", "LOCK", "ROW", 
		  "ALLOCATE", "DSNHATTR", "LOCKMAX", 
		  "ROWS", "ALLOW", "DSSIZE", "LOCKSIZE", "RRN", 
		  "ALTER", "DYNAMIC", "LONG", "RUN", 
		  "AND", "EACH", "LOOP", "SAVEPOINT", 
		  "ANY", "EDITPROC", "MAXVALUE", "SCHEMA", 
		  "AS", "ELSE", "MICROSECOND", "SCRATCHPAD", 
		  "ASSOCIATE", "ELSEIF", "MICROSECONDS", "SECOND", 
		  "ASUTIME", "ENCODING", "MINUTE", "SECONDS", 
		  "AUDIT", "END", "MINUTES", "SECQTY", 
		  "AUTHORIZATION", "END-EXEC", "MINVALUE", "SECURITY", 
		  "AUX", "END-EXEC1", "MODE", "SELECT", 
		  "AUXILIARY", "ERASE", "MODIFIES", "SENSITIVE", 
		  "BEFORE", "ESCAPE", "MONTH", "SET", 
		  "BEGIN", "EXCEPT", "MONTHS", "SIGNAL", 
		  "BETWEEN", "EXCEPTION", "NEW", "SIMPLE", 
		  "BINARY", "EXCLUDING", "NEW_TABLE", "SOME", 
		  "BUFFERPOOL", "EXECUTE", "NO", "SOURCE", 
		  "BY", "EXISTS", "NOCACHE", "SPECIFIC", 
		  "CACHE", "EXIT", "NOCYCLE", "SQL", 
		  "CALL", "EXTERNAL", "NODENAME", "SQLID", 
		  "CALLED", "FENCED", "NODENUMBER", "STANDARD", 
		  "CAPTURE", "FETCH", "NOMAXVALUE", "START", 
		  "CARDINALITY", "FIELDPROC", "NOMINVALUE", "STATIC", 
		  "CASCADED", "FILE", "NOORDER", "STAY", 
		  "CASE", "FINAL", "NOT", "STOGROUP", 
		  "CAST", "FOR", "NULL", "STORES", 
		  "CCSID", "FOREIGN", "NULLS", "STYLE", 
		  "CHAR", "FREE", "NUMPARTS", "SUBPAGES", 
		  "CHARACTER", "FROM", "OBID", "SUBSTRING", 
		  "CHECK", "FULL", "OF", "SYNONYM", 
		  "CLOSE", "FUNCTION", "OLD", "SYSFUN", 
		  "CLUSTER", "GENERAL", "OLD_TABLE", "SYSIBM", 
		  "COLLECTION", "GENERATED", "ON", "SYSPROC", 
		  "COLLID", "GET", "OPEN", "SYSTEM", 
		  "COLUMN", "GLOBAL", "OPTIMIZATION", "TABLE", 
		  "COMMENT", "GO", "OPTIMIZE", "TABLESPACE", 
		  "COMMIT", "GOTO", "OPTION", "THEN", 
		  "CONCAT", "GRANT", "OR", "TO", 
		  "CONDITION", "GRAPHIC", "ORDER", "TRANSACTION", 
		  "CONNECT", "GROUP", "OUT", "TRIGGER", 
		  "CONNECTION", "HANDLER", "OUTER", "TRIM", 
		  "CONSTRAINT", "HAVING", "OVERRIDING", "TYPE", 
		  "CONTAINS", "HOLD", "PACKAGE", "UNDO", 
		  "CONTINUE", "HOUR", "PARAMETER", "UNION", 
		  "COUNT", "HOURS", "PART", "UNIQUE", 
		  "COUNT_BIG", "IDENTITY", "PARTITION", "UNTIL", 
		  "CREATE", "IF", "PATH", "UPDATE", 
		  "CROSS", "IMMEDIATE", "PIECESIZE", "USAGE", 
		  "CURRENT", "IN", "PLAN", "USER", 
		  "CURRENT_DATE", "INCLUDING", "POSITION", "USING", 
		  "CURRENT_LC_CTYPE", "INCREMENT", "PRECISION", "VALIDPROC", 
		  "CURRENT_PATH", "INDEX", "PREPARE", "VALUES", 
		  "CURRENT_SERVER", "INDICATOR", "PRIMARY", "VARIABLE", 
		  "CURRENT_TIME", "INHERIT", "PRIQTY", "VARIANT", 
		  "CURRENT_TIMESTAMP", "INNER", "PRIVILEGES", "VCAT", 
		  "CURRENT_TIMEZONE", "INOUT", "PROCEDURE", "VIEW", 
		  "CURRENT_USER", "INSENSITIVE", "PROGRAM", "VOLUMES", 
		  "CURSOR", "INSERT", "PSID", "WHEN", 
		  "CYCLE", "INTEGRITY", "QUERYNO", "WHERE", 
		  "DATA", "INTO", "READ", "WHILE", 
		  "DATABASE", "IS", "READS", "WITH", 
		  "DAY", "ISOBID", "RECOVERY", "WLM", 
		  "DAYS", "ISOLATION", "REFERENCES", "WRITE", 
		  "DB2GENERAL", "ITERATE", "REFERENCING", "YEAR", 
		  "DB2GENRL", "JAR", "RELEASE", "YEARS", 
		  "DB2SQL", "JAVA", "RENAME", 
		  "DBINFO", "JOIN", "REPEAT", 
		  "DECLARE", "KEY", "RESET",  
		  "DEFAULT", "LABEL", "RESIGNAL", 
		  "DEFAULTS", "LANGUAGE", "RESTART", 
		  "DEFINITION", "LC_CTYPE", "RESTRICT", 
		  "DELETE", "LEAVE", "RESULT", "", 
		  "DESCRIPTOR", "LEFT", "RESULT_SET_LOCATOR", 
		  "DETERMINISTIC", "LIKE", "RETURN", 
		  "DISALLOW", "LINKTYPE", "RETURNS", 
		  "DISCONNECT", "LOCAL", "REVOKE",  
	]
	
ERR_TOO_LONG 			= "TOO LONG"
ERR_QUOTED				= "QUOTED"
ERR_RESERVED_ORACLE	= "RESERVED_ORACLE"
ERR_RESERVED_DB2		= "RESERVED_DB2"
ERR_INVALID_USERNAME = "INVALID_USERNAME"
ERR_UPOSTAPP_NOT_ALLOWED = "UPOSTAPP_NOT_ALLOWED"

VALID_USERNAMES		= ["POSTCFG",	"POSTMON",	"POSTAUD",	"POSTPART", "POSTAPP", "POSTSEC", "POSTSERV", "POSTWEB", "PAYSECOP", "PAYJOBS", "POSTOFF"]

UPOSTAPP_USER = "UPOSTAPP"
		
#---------------------------------------------------------------------------
def CheckIdentifierLegality(identifier, type):
	errs = []
	
	if (((identifier[0] == "'") and (identifier[-1] == "'")) or ((identifier[0] == '"') and (identifier[-1] == '"'))):
		errs.append(ERR_QUOTED)
	if (string.upper(identifier) in ORACLE_RESERVED_WORDS and not ((type == ID_TYPE_PROC_PARAM) or (type == ID_TYPE_LOCAL_VAR)) ):
		errs.append(ERR_RESERVED_ORACLE)
	if( string.upper(identifier) in DB2_RESERVED_WORDS and not ((type == ID_TYPE_PROC_PARAM) or (type == ID_TYPE_LOCAL_VAR)) ):
		errs.append(ERR_RESERVED_DB2)
	
	if (type == ID_TYPE_USERNAME):
		if (not string.upper(identifier) in VALID_USERNAMES):
			if (string.upper(identifier) == UPOSTAPP_USER):
				errs.append(ERR_UPOSTAPP_NOT_ALLOWED)
			else:
				errs.append(ERR_INVALID_USERNAME)
	
	max_len = IDENTIFIER_LIMITS[type]
	id_len = len(identifier)
	if (id_len > max_len):
		errs.append(ERR_TOO_LONG)
		
	return errs
	
#---------------------------------------------------------------------------

def TabOut(count, s=""):
	while(count > 0):
		s = '\t' + s
		count = count - 1
	return s
	
#---------------------------------------------------------------------------

def RightPad(s, wid, ch):
	while(len(s) < wid):
		s = s + ch
	return s

#---------------------------------------------------------------------------
def writeLine(file, line):
	if (file is None):
		print line
	else:
		file.write(line + "\n")

#---------------------------------------------------------------------------
def Coalesce(data):
	new_data = []
	for item in data:
		if ((type(item) == types.ListType) or (type(item) == types.TupleType)):
			for item in Coalesce(item):
				new_data.append(item)
		else:
			if (item is not None):
				new_data.append(item)
	return new_data

#---------------------------------------------------------------------------
def TabOutLines(tabcount, lines):
	new_lines = []
	for line in Coalesce(lines):
		new_lines.append(TabOut(tabcount, line))
	return new_lines

#---------------------------------------------------------------------------
def Crunch(lines):
	new_lines = []
	for line in Coalesce(lines):
		new_lines.append(string.strip(line))
	return string.join(new_lines, " ")

#---------------------------------------------------------------------------
def SuffixAllButLast(lines, suffix):
	new_lines = []
	for idx in range(len(lines)-1):
		line = lines[idx]
		new_lines.append(line + suffix)
	new_lines.append(lines[-1])
	return new_lines

#---------------------------------------------------------------------------
def writeFile(filename, data, append=1):
	file = None

	if (filename is not None):
		mode = "w"
		if (append == 1):
			mode = "a"
		file = open(filename, mode)

	for item in Coalesce(data):
		writeLine(file, item)

	if (file is not None):
		file.close()

#---------------------------------------------------------------------------		
def renameObjectTags(source_dir, filespec, prefix, suffix, newgroup):
	sh = Shell.Shell(False)
	re_begin_object = re.compile("--\[BEGIN OBJECT: NAME\((\S+?)\) GROUP\((\S+?)\) TYPE\((\S+?)\) ID\((\d+)\)( VERSION\((\S+?)\))?\]--")
	for source_file in glob.glob(sh.joinPaths(source_dir, filespec)):
		sh.log("  ["+source_file+"]")
		output_file = open(sh.joinPaths(source_dir, prefix + suffix + os.path.splitext(source_file)[1]), "w+")
		for line in open(source_file, "r"):
			obj_begin_tag = re_begin_object.search(line)
			if (obj_begin_tag is not None):
				line = re.sub("GROUP\(\S+?\)", "GROUP("+newgroup+")", line)
			output_file.write(line)
		output_file.close()
		sh.delFile(source_file)

#---------------------------------------------------------------------------		
def renameFileObjectTags(source_file_spec, newgroup):
	sh = Shell.Shell(False)
	re_begin_object = re.compile("--\[BEGIN OBJECT: NAME\((\S+?)\) GROUP\((\S+?)\) TYPE\((\S+?)\) ID\((\d+)\)( VERSION\((\S+?)\))?\]--")
	sh.log("  ["+source_file_spec+"]")
	for source_file in glob.glob(source_file_spec):
		output_file = open(source_file + ".temp", "w+")
		for line in open(source_file, "r"):
			obj_begin_tag = re_begin_object.search(line)
			if (obj_begin_tag is not None):
				line = re.sub("GROUP\(\S+?\)", "GROUP("+newgroup+")", line)
			output_file.write(line)
		output_file.close()
		sh.delFile(source_file)
		os.rename(source_file + ".temp", source_file)
