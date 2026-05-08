#!/usr/bin/python
# -*- coding: UTF-8 -*-

"""
 Copyright (c) 2014 by ACI Worldwide, Inc.
 All rights reserved.

 This software is the confidential and proprietary information
 of ACI Worldwide Inc ("Confidential Information"). You shall
 not disclose such Confidential Information and shall use it
 only in accordance with the terms of the license agreement
 you entered with ACI Worldwide Inc.
"""

import popen2
import os
import sys
import signal
from threading import Thread

#===============================================================================
# Command utility class used to read from input/output/error pipes.
class ProcessCommand(object):

	#---------------------------------------------------------------------------#
	# Default initializer.
	def __init__(this, command):
		this.command = command
		this.process = None
		this.output = None
		this.errout = None
		this.childerr = None
		this.ret_code = None

	#---------------------------------------------------------------------------#
	# Utility method to control process flow and avoid deadlocks. Running the 
	# read error stream in a another thread.
	def run(this):
		
		# Method representing the thread's activity.
		def target():
			if not this.childerr is None:
				this.errout = this.childerr.readlines()

		this.process = popen2.Popen3(this.command, True)
		this.childerr = this.process.childerr

		thread = Thread(target=target)
		thread.start()
		
		this.output = this.process.fromchild.readlines()
		this.ret_code = this.process.wait()

		thread.join()

		if not this.errout is None:
			this.output += this.errout
			
	#---------------------------------------------------------------------------#
	# Return exit code and output
	def getOutputAndExit(this):
		return os.WEXITSTATUS(this.ret_code), this.output

#===============================================================================
