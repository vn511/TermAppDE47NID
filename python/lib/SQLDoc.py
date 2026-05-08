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

import re
import string

#
# This module exists to provide classes and routines for dealing with "SQLDoc"
# comments.
#

###############################################################################

class Doc:
	TAG_PATTERN = re.compile("@(\\S+)\\s+(\\w+)$")

	#---------------------------------------------------------------------------#
	def __init__(this, comment):
		this.comment = comment
		this.description = []
		this.columns = {}
		this.table = None

		this.parseComment(comment)
		
	#---------------------------------------------------------------------------#
	def setTable(this, table):
		this.table = table
		
	#---------------------------------------------------------------------------#
	def getColumns(this):
		return this.columns.keys()

	#---------------------------------------------------------------------------#
	def parseComment(this, comment):
		# Very simplistic parsing: we're basically assuming that it's well
		# laid out.
		lines = re.split("\\s+\\*\\s*", comment)
		
		# The first line and last line are discarded because they should only
		# consist of the start and end tokens for a block comment. We assert
		# this in case someone's formatted something odd
		if (not lines[0].startswith("/**")):
			raise "Badly formatted SQLDoc block, first line should start with '/**' only"
		if (not lines[-1].endswith("/")):	# The leading * has been consumed
			raise "Badly formatted SQLDoc block, last line should end with '*/' only"
		
		lines = lines[1:-1]
		line_buffer = this.description
		for line in lines:
			# Lines may contain a newline character. This happens (for example) when
			# a line in the block comment straddles a line but the second line doesn't
			# start with a '*'. We strip out the newlines and treat this case as though
			# it were a single line
			m = Doc.TAG_PATTERN.search(line)
			if (m is not None):
				tag = m.group(1)
				value = m.group(2)
				if (tag.lower() == "column"):
					line_buffer = []
					this.columns[value.lower()] = line_buffer
				else:
					raise "Unsupported tag: '"+str(tag)+"'"
			else:
				line_buffer.append(line)
		
	#---------------------------------------------------------------------------#
	def toHTML(this, stylesheet=None):
		css = ""
		if (stylesheet is not None):
			css = "	<LINK REL='StyleSheet' HREF='"+stylesheet+"' MEDIA>",
		lines = \
			[
			"<HTML>",
			"<HEAD>",
			"	<TITLE>" + this.table.getName() + "</TITLE>",
			css,
			"</HEAD>",
			"<BODY>",
			"	<H1>" + this.table.getName() + "</H1>",
			"	<P>"
			]
			
		lines = lines + this.description

		lines = lines + \
			[
			"	</P>",
			"	<P>",
			"	<TABLE CELLPADDING=2 CELLSPACING=0 BORDER=1>",
			"	<TR>",
			"		<TD BGCOLOR=SILVER VALIGN=TOP><P ALIGN=CENTER>Column</TD>",
			"		<TD BGCOLOR=SILVER VALIGN=TOP><P ALIGN=CENTER>Type</TD>",
			"		<TD BGCOLOR=SILVER VALIGN=TOP><P ALIGN=CENTER>Nullable</TD>",
			"		<TD BGCOLOR=SILVER VALIGN=TOP><P ALIGN=CENTER>Default</TD>",
			"	</TR>"
			]

		descriptions = []		
		for column in this.table.getColumns():
			column_name = column.getName()

			column = this.table.getColumn(column_name)
			column_type = column.getDataType().toTSQLString()
			nullable = "No"
			if (column.isNullable()):
				nullable = "Yes"
			default_value = "&nbsp;"
			if (column.getDefaultVal() is not None):
				default_value = column.getDefaultVal().toTSQLString()

			if (this.columns.has_key(column_name.lower())):
				descriptions.append([column_name, this.columns[column_name.lower()]])
				column_name_ref = "<A HREF='#" + column_name + "'>" + column_name + "</A>"
			else:
				column_name_ref = column_name

			lines = lines + \
				[
				"	<TR>",
				"		<TD VALIGN=TOP><P ALIGN=LEFT>" + column_name_ref + "</TD>",
				"		<TD VALIGN=TOP><P ALIGN=LEFT>" + column_type + "</TD>",
				"		<TD VALIGN=TOP><P ALIGN=LEFT>" + nullable + "</TD>",
				"		<TD VALIGN=TOP><P ALIGN=LEFT>" + default_value + "</TD>",
				"	</TR>",
				]
	
		lines = lines + \
			[
			"	</TABLE>",
			"	</P>",
			""
			]

		lines = lines + \
			[
			"	<H2>Constraints</H2>"
			]

		#
		# Primary key
		#
		pk = this.table.getPrimaryKeyConstraint()
		if (pk is not None):
			lines = lines + \
				[
				"	<P>",
				"	PRIMARY KEY " + pk.getColumnList(),
				"	</P>",
				]

		#
		# Uniqueness constraints
		#
		uq_list = this.table.getUniqueConstraints()
		if (len(uq_list) > 0):
			lines.append("	<P>")
		for uq in uq_list:
			lines = lines + \
				[
				"	UNIQUE " + uq.getColumnList() + "<BR>",
				]
		if (len(uq_list) > 0):
			lines.append("	</P>")

		#
		# Foreign key
		#
		fk_list = this.table.getForeignKeyConstraints()
		if (len(fk_list) > 0):
			lines.append("	<P>")
		for fk in fk_list:
			lines = lines + \
				[
				"	FOREIGN KEY " + fk.getLocalColumnList() + " REFERENCES " + fk.getForeignTableName() + fk.getForeignColumnList() + "<BR>",
				]
		if (len(fk_list) > 0):
			lines.append("	</P>")

		#
		# Check constraints
		#
		ck_list = this.table.getCheckConstraints()
		if (len(ck_list) > 0):
			lines.append("	<P>")
		for ck in ck_list:
			lines = lines + \
				[
				"	CHECK " + ck.getExpression().toTSQLString() + "<BR>",
				]
		if (len(ck_list) > 0):
			lines.append("	</P>")
		
		#
		# Indexes
		#
		ix_list = this.table.getIndices()
		if (len(ix_list) > 0):
			lines.append("	<P>")
		for ix in ix_list:
			lines = lines + \
				[
				"	INDEX " + ix.getColumnList() + "<BR>",
				]
		if (len(ix_list) > 0):
			lines.append("	</P>")

		if (len(descriptions) > 0):
			lines = lines + \
				[
				"	<H2>Column Descriptions</H2>",
				]
			for (name,desc) in descriptions:
				lines = lines + \
					[
					"	<H3><A NAME='"+name+"'>"+name+"</A></H3>",
					"	<P>",
					"	"+string.join(desc, "\n\t"),
					"	</P>",
					]

		lines = lines + \
			[
			"</BODY>",
			"</HTML>"
			]

		return lines
