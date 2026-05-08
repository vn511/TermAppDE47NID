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

################################################################################

class BaseException(Exception):
	
	#---------------------------------------------------------------------------#
	def __init__(this):
		Exception.__init__(this)
		return
		
################################################################################

class ConfigError(BaseException):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg=None):
		BaseException.__init__(this)
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return str(this.msg)
		
################################################################################

class ConfigOptionTypeInvalid(ConfigError):
	
	#---------------------------------------------------------------------------#
	def __init__(this, option, expected_type):
		ConfigError.__init__(this)
		this.option = option
		this.expected_type = expected_type
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return \
			"\r" + \
			" Error            : Invalid Configuration Option Type\n" + \
			" Config Option    : " + this.option + "\n" + \
			" Expected Type(s) : " + this.expected_type
		
################################################################################

class ConfigOptionMissing(ConfigError):
	
	#---------------------------------------------------------------------------#
	def __init__(this, option):
		ConfigError.__init__(this)
		this.option = option
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return \
			"\r" + \
			" Error         : Missing Configuration Option\n" + \
			" Config Option : " + this.option + "\n"
				
################################################################################

class ConfigKeyMissing(ConfigError):
	
	#---------------------------------------------------------------------------#
	def __init__(this, option, key):
		ConfigError.__init__(this)
		this.option = option
		this.key = key
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return \
			"\r" + \
			" Error         : Missing Configuration Key\n" + \
			" Config Option : " + this.option + "\n" + \
			" Config Key    : " + this.key
				
################################################################################

class ConfigKeyTypeInvalid(ConfigError):
	
	#---------------------------------------------------------------------------#
	def __init__(this, option, key, expected_type):
		ConfigError.__init__(this)
		this.option = option
		this.key = key
		this.expected_type = expected_type
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return \
			"\r" + \
			" Error            : Invalid Configuration Key Type\n" + \
			" Config Option    : " + this.option + "\n" + \
			" Config Key       : " + this.key + "\n" + \
			" Expected Type(s) : " + this.expected_type
		
################################################################################

class ConfigKeyInvalid(ConfigError):
	
	#---------------------------------------------------------------------------#
	def __init__(this, option, key, err_msg):
		ConfigError.__init__(this)
		this.option = option
		this.key = key
		this.err_msg = err_msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return \
			"\r" + \
			" Error            : Invalid Configuration Key:  " + this.err_msg  + "\n" + \
			" Config Option    : " + this.option + "\n" + \
			" Config Key       : " + this.key + "\n"
		
################################################################################

class ConfigInvalid(ConfigError):
	
	#---------------------------------------------------------------------------#
	def __init__(this, option, err_msg):
		ConfigError.__init__(this)
		this.option = option
		this.err_msg = err_msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return \
			"\r" + \
			" Error            : " + this.err_msg + "\n" + \
			" Config Option    : " + this.option
		
################################################################################

class ConfigFileMissing(ConfigError):
	
	#---------------------------------------------------------------------------#
	def __init__(this, option, key, filename):
		ConfigError.__init__(this)
		this.option = option
		
		if (key == ""):
			this.key = "-"
		else:
			this.key = key
		
		this.filename = filename
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return \
			"\r" + \
			" Error         : File Not Found\n" + \
			" Config Option : " + this.option + "\n" + \
			" Config Key    : " + this.key + "\n" + \
			" Filename      : " + this.filename

################################################################################

class BuildError(BaseException):
	
	#---------------------------------------------------------------------------#
	def __init__(this, msg):
		BaseException.__init__(this)
		this.msg = msg
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return str(this.msg)

################################################################################

class FileDoesNotExist(BaseException):
	
	#---------------------------------------------------------------------------#
	def __init__(this, file):
		BaseException.__init__(this)
		this.file = file
		
	#---------------------------------------------------------------------------#
	def __str__(this):
		return "File not found: "+str(this.file)
