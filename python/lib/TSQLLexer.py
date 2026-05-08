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

import string,sys,re

#==============================================================================
# Abstract base class defining the interface lexer implementations must honour
#==============================================================================
class AbstractTSQLLexer:
	#---------------------------------------------------------------------------
	def __init__(this):
		pass
		
	#---------------------------------------------------------------------------
	def isComment(this, token):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".isComment()"

	#---------------------------------------------------------------------------
	def hasMoreTokens(this, look_ahead=1):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".hasMoreTokens()"

	#---------------------------------------------------------------------------
	# Implementations should return the next token as a tuple. The first element
	# of the tuple should contain the token unaltered. The second element should
	# contain an uppercase version of the token. This call should not consume any
	# tokens.
	# If hasMoreTokens() returns False, or if the look_ahead is out of range of the
	# remaining tokens, this method should return the tuple (None,None)
	def peekNextToken(this, look_ahead=1):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".peekNextToken()"

	#---------------------------------------------------------------------------
	# Implementations should return the same value as a call to peekNextToken() and
	# consume the token returned.
	def getNextToken(this):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".getNextToken()"
		
	#---------------------------------------------------------------------------
	# Implementations should return a textual description of the current position in
	# the input source. The more descriptive the better.
	def getPosition(this):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".getPosition()"

#==============================================================================
class Token:
	#---------------------------------------------------------------------------
	def __init__(this, value, line_number):
		this.value = value
		this.line_number = line_number

	#---------------------------------------------------------------------------
	def getLineNumber(this):
		return this.line_number

	#---------------------------------------------------------------------------
	def isEmpty(this):
		return (this.value == "")

	#---------------------------------------------------------------------------
	def __str__(this):
		return this.value
		
#==============================================================================
class TSQLLexer(AbstractTSQLLexer):
	BLOCK_COMMENT_OPEN 	= "/*"
	LINE_COMMENT = "--"

	BLOCK_TOKENS = \
		[
			# Three-tuple: start, end, escape
			("N'",	"'",		"'"),
			("'",		"'",		"'"),
			('"',		'"',		None),
			("/*",	"*/",		None),
			("--",	None, 	None)
		]

	SPLIT_TOKENS = ["!=", '<=','>=','<>','-','+','*','/','(',')',',','=','<','>','&','%']
	
	MAGIC_TOKEN = '{TOKEN}'

	#---------------------------------------------------------------------------
	def __init__(this, lines):
		AbstractTSQLLexer.__init__(this)
		this.token_positions = {}
		this.tokens = []
		this.token_idx = 0
		
		this.block_buffer = None
		this.block_end_char = None
		this.block_escape_char = None
		
		# Make sure the tokens are sorted by length so they can be added
		# in any order
		TSQLLexer.SPLIT_TOKENS.sort(this.cmpSplitTokens)
		
		single_char_tokens = []
		multi_char_tokens = []
		for token in TSQLLexer.SPLIT_TOKENS:
			if (len(token) == 1):
				single_char_tokens.append(token)
			else:
				multi_char_tokens.append(token)
		
		this.undo_tokens = {}
		for multi_char_token in multi_char_tokens:
			match_count = 0
			for single_char_token in single_char_tokens:
				if (multi_char_token.find(single_char_token) != -1):
					match_count = match_count + 1
			if (match_count > 0):
				undo_orig = ""
				for char in multi_char_token:
					if (char in single_char_tokens):
						undo_orig = undo_orig + TSQLLexer.MAGIC_TOKEN + char + TSQLLexer.MAGIC_TOKEN
					else:
						undo_orig = undo_orig + char
				
				undo_orig = TSQLLexer.MAGIC_TOKEN + undo_orig + TSQLLexer.MAGIC_TOKEN
				undo_replace = TSQLLexer.MAGIC_TOKEN+multi_char_token+TSQLLexer.MAGIC_TOKEN
				this.undo_tokens[undo_orig] = undo_replace

		# Make sure the block tokens are sorted by length of the starting token 
		# so they can be added in any order
		TSQLLexer.BLOCK_TOKENS.sort(this.cmpBlockTokens)
		
		this.line_number = 1
		
		this.tokenizeLines(lines)
	
	#---------------------------------------------------------------------------	
	def cmpSplitTokens(this, a, b):
		return cmp(len(b), len(a))
		
	#---------------------------------------------------------------------------	
	def cmpBlockTokens(this, a, b):
		return cmp(len(b[0]), len(a[0]))

	#---------------------------------------------------------------------------
	def isComment(this, token):
		if (token is None):
			return False
		if ((token.startswith(TSQLLexer.BLOCK_COMMENT_OPEN)) or (token.startswith(TSQLLexer.LINE_COMMENT))):
			return True
		return False

	#---------------------------------------------------------------------------
	def hasMoreTokens(this, look_ahead=1):
		return (this.token_idx+look_ahead-1 < len(this.tokens))

	#---------------------------------------------------------------------------
	def peekNextToken(this, look_ahead=1):
		if (not this.hasMoreTokens(look_ahead)):
			return (None, None)
			
		cur_token = this.tokens[this.token_idx+look_ahead-1]
		return (str(cur_token), str(cur_token).upper())

	#---------------------------------------------------------------------------
	def getNextToken(this):
		next_token = this.peekNextToken()
		this.token_idx = this.token_idx + 1
		return next_token
		
	#---------------------------------------------------------------------------
	def getPosition(this):
		try:
			cur_token = this.tokens[this.token_idx]
			line_num = str(cur_token.getLineNumber())
		except IndexError:
			line_num = "EOF"
			
		next_token = None
		if (len(this.tokens) > this.token_idx+1):
			next_token = this.tokens[this.token_idx+1]
		return "Line: "+line_num+"; Next Token: {"+str(next_token)+"}"

	#---------------------------------------------------------------------------
	def tokenizeNonWSSimpleTokens(this, s):
		for split_token in TSQLLexer.SPLIT_TOKENS:
			s = s.replace(split_token, TSQLLexer.MAGIC_TOKEN + split_token + TSQLLexer.MAGIC_TOKEN)
			
		for key in this.undo_tokens.keys():
			s = s.replace(key, this.undo_tokens[key])

		token_strings = s.split(TSQLLexer.MAGIC_TOKEN)
		tokens = []
		for token in token_strings:
			tokens.append(Token(token, this.line_number))
		return tokens

	#---------------------------------------------------------------------------
	def tokenizeSimpleTokens(this, s):
		ws_tokens = re.split('\s+', s)
		tokens = []
		for sub_token in ws_tokens:
			tokens = tokens + this.tokenizeNonWSSimpleTokens(sub_token)
		
		return tokens

	#---------------------------------------------------------------------------
	def findNextBlockStart(this, line, base_idx):
		min_start_idx = None
		min_entry = (-1,None,None,None)
		for entry in TSQLLexer.BLOCK_TOKENS:
			(start_char, end_char, escape_char) = entry
			start_idx = line.find(start_char, base_idx)
			
			if (start_idx != -1):
				if ((min_start_idx is None) or (start_idx < min_start_idx)):
					min_start_idx = start_idx
					min_entry = (start_idx,) + entry
			
		return min_entry

	#---------------------------------------------------------------------------
	def tokenizeBlockTokens(this, line):
		tokens = []
		
		base_idx = 0
		if (this.block_buffer is None):
			(start_idx, start_char, end_char, escape_char) = this.findNextBlockStart(line, base_idx)
		else:
			start_idx = 0
			start_char = ''
			end_char = this.block_end_char
			escape_char = this.block_escape_char
			
		while (start_idx != -1):
			tokens = tokens + this.tokenizeSimpleTokens(line[base_idx:start_idx])
			
			# Find the end of the string, taking escape characters into account
			idx = start_idx+len(start_char)
			while(True):
				if (end_char is not None):
					next_idx = line.find(end_char, idx)
				else:
					next_idx = len(line)
				if (next_idx == -1):
					# This block token wraps, buffer it and return
					if (this.block_buffer is None):
						this.block_buffer = line[start_idx:]
						this.block_end_char = end_char
						this.block_escape_char = escape_char
					else:
						this.block_buffer = this.block_buffer + line[base_idx:]
					return tokens
				
				if (escape_char is not None):
					if ((next_idx+len(end_char) < len(line)) and (line[next_idx+len(end_char):].startswith(escape_char))):
						# This string terminator is escaped, skip it
						idx = next_idx+len(end_char)+1
						continue
				
				# Found the end of the current string, store the string as a single token
				len_end_char = 0
				if (end_char is not None):
					len_end_char = len(end_char)
				token_string = line[start_idx:next_idx+len_end_char]
				if (this.block_buffer is not None):
					token_string = this.block_buffer + token_string
					this.block_buffer = None
				tokens.append(Token(token_string, this.line_number))
				base_idx = next_idx+len_end_char
				break

			(start_idx, start_char, end_char, escape_char) = this.findNextBlockStart(line, base_idx)
			
		# Handle the remainder of the string (or the entire string if it contained no block tokens)
		tokens = tokens + this.tokenizeSimpleTokens(line[base_idx:])

		return tokens

	#---------------------------------------------------------------------------
	def tokenizeLines(this, lines):
		for line in lines:
			for token in this.tokenizeBlockTokens(line):
				if (not token.isEmpty()):
					this.tokens.append(token)
			this.line_number = this.line_number + 1

