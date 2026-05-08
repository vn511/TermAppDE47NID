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

import fnmatch
import glob
import os
import re
import shutil
import stat
import string
import sys
import tempfile
import win32api
import win32con

#
# This class abstracts common complex routines provided by the underlying
# OS shell and provides simple logging facilities useful during debugging
# of build scripts.
#

class Shell:
	#---------------------------------------------------------------------------#
	def __init__(this, verbose=False):
		this.verbose = verbose
		this.dir_stack = []

	#---------------------------------------------------------------------------#
	def log(this, msg=""):
		print "  " + str(msg)
		
	#---------------------------------------------------------------------------#
	def logSubInfo(this, msg):
		print "   [" + str(msg) + "]"

	#---------------------------------------------------------------------------#
	def logDetail(this, msg):
		if (this.verbose):
			print msg

	#---------------------------------------------------------------------------#
	def logBanner(this, msg):
		print ""
		print "=" * 78
		print msg
		print "=" * 78
		print ""
			
	#---------------------------------------------------------------------------#
	def logHeader(this, msg):
		print ""
		print "[ " + msg + " ]" + ('=' * (74 - len(msg)))
		print ""
		
	#---------------------------------------------------------------------------#
	def logSubHeader(this, title):
		print ""
		print "  [ " + title + " ]" + "-" * (72 - len(title))
		print ""
	
	#---------------------------------------------------------------------------#
	def logCritical(this, msg):
		print "  " + msg

	#---------------------------------------------------------------------------#
	def popDir(this):
		dir = this.dir_stack[-1]
		this.dir_stack = this.dir_stack[0:-1]
		try:
			os.chdir (dir)
			this.logDetail("[shell popDir: " + os.getcwd() + "]")
		except:
			this.logCritical("[shell popDir: cannot change to " + dir + "]")
			sys.exit (1)

	#---------------------------------------------------------------------------#
	def pushDir(this, dir):
		this.dir_stack.append(os.getcwd())
		try:
			os.chdir (dir)
			this.logDetail("[shell pushDir: " + os.getcwd() + "]")
		except:
			this.logCritical("[shell pushDir: cannot change to " + dir + "]")
			sys.exit (1)
			
	#---------------------------------------------------------------------------#
	def getCurDir(this):
		return os.getcwd()

	#---------------------------------------------------------------------------#
	def isDir(this, dir):
		return os.path.isdir (dir)

	#---------------------------------------------------------------------------#
	def isFile(this, file):
		return os.path.isfile(file)
		
	#---------------------------------------------------------------------------#
	# Check if an item exists. Note that on Windows this is a case insensitive 
	# match. If a case sensitive match is required use the exists2 method.
	def exists(this, path):
		return os.path.exists(path)
		
	#---------------------------------------------------------------------------#
	# Check that a file or directory named item exists in the specified location.
	# It does a case sensitive match by default
	def exists2(this, location, item, case_sensitive=True):
		for f in os.listdir(location):
			if not case_sensitive:
				f = f.lower()
				item = item.lower()
			if f == item:
				return True
		return False
		
	#---------------------------------------------------------------------------#
	def splitPath(this, path):
		return os.path.split(path)
		
	#---------------------------------------------------------------------------#
	def splitExt(this, path):
		return os.path.splitext(path)
		
	#---------------------------------------------------------------------------#
	def realPath(this, path):
		return os.path.realpath(path)
		
	#---------------------------------------------------------------------------#
	def normPath(this, path):
		return os.path.normpath(path)

	#---------------------------------------------------------------------------#
	# Makes all intermediate directories.
	def makeAllDirs(this, dir):
		this.logDetail("[shell makeAllDirs: " + dir + "]")
		if not this.isDir(dir):
			os.makedirs(dir)

	#---------------------------------------------------------------------------#
	# Converts a Java package into a path
	def packageToPath(this, package):
		return os.path.normpath(package.replace(".", "/"))

	#---------------------------------------------------------------------------#
	# Attempts to resolve path1 relative to path2. If there is no common part
	# between the paths, returns path1 (e.g. the files are on different drives)
	def relativePath(this, path1, path2):
		path1 = this.absPath(path1)
		path2 = this.absPath(path2)
		
		path1 = this.normPath(path1).replace("/", "\\")
		path2 = this.normPath(path2).replace("/", "\\")		
		
		# if no common part return absolute path1
		if (os.path.commonprefix([path1,path2])==""):
			return path1
		
		path1_tokens = path1.split("\\")
		
		# if path2 indicates a file use only the directory part
		if this.isDir(path2):
			path2_tokens = path2.split("\\")
		else:
			path2_tokens = this.splitPath(path2)[0].split("\\")
		
		# determine the index of the last common part
		len_shortest = min(len(path1_tokens),len(path2_tokens))	
		i=0
		while ((i < len_shortest) and (path1_tokens[i] == path2_tokens[i])):
			i += 1
		last_common_token = i;
		
		relative_path = ""
		for i in range(last_common_token,len(path2_tokens)):
			relative_path = this.joinPaths(relative_path, "..")
			
		for i in range(last_common_token,len(path1_tokens)):
			relative_path = this.joinPaths(relative_path, path1_tokens[i])
		
		return relative_path
		
	#---------------------------------------------------------------------------#
	# Replace all occurrences of a list of markers with new values. The input
	# list should be a list of string pairs. The first member of the pair is
	# replaced with the second member.
	#
	# This method will operate correctly if the source and destination files
	# are the same. Do not expect it to operate efficiently on humongous files.
	def sedFile(this, file_in, file_out, list):
		this.logDetail("[shell sed: " + file_in + " --> " + file_out + "]")

		lines = open(file_in, "r").readlines()
		file  = open(file_out, "w+")
		for line in lines:
			for (str, val) in list:
				line = string.replace (line, str, val)
			file.write(line)
		file.close()

	#---------------------------------------------------------------------------#
	# convert to POSIX EOL (from '0x0d 0x0a' to '0x0a', from  '\r\n' to '\n'
	def convertEOLToPOSIX(this, source, target, critical=0):
		this.logDetail("[shell convert EOL to POSIX: " + source + " to " + target + "]")
		try:
			input = open(source, 'r')
			output= open(target, 'wb')

			for line in input.readlines():
				output.write(line.rstrip() + '\n')
		except (IOError, os.error), why:
			if (critical):
				this.logCritical("[Can't convert EOL for %s to %s: %s" % (`source`, `target`, str(why)) + "]")
				sys.exit (1)

	#---------------------------------------------------------------------------#
	# convert to POSIX EOL (from '0x0a' to '0x0d 0x0a', from  '\n' to '\r\n'
	def convertEOLFromPOSIX(this, source, target, critical=0):
		this.logDetail("[shell convert EOL from POSIX: " + source + " to " + target + "]")
		try:
			input = open(source, 'r')
			output= open(target, 'wb')

			for line in input.readlines():
				output.write(line.rstrip() + '\r\n')
		except (IOError, os.error), why:
			if (critical):
				this.logCritical("[Can't convert EOL for %s to %s: %s" % (`source`, `target`, str(why)) + "]")
				sys.exit (1)

	#---------------------------------------------------------------------------#
	def delFile (this, filename):
		this.logDetail("[shell delFile: " + filename + "]")
		if (os.path.isfile(filename)):
			os.remove(filename)
			
	#---------------------------------------------------------------------------#
	def delFiles(this, filespec):
		for filename in glob.glob(filespec):
			this.delFile(filename)

	#---------------------------------------------------------------------------#
	def delDir (this, dirname):
		this.logDetail("[shell delDir: " + dirname + "]")
		if (os.path.isdir(dirname)):
			for (root, dirs, files) in os.walk(dirname, topdown=False):
				for name in files:
					os.remove(os.path.join(root, name))
				for name in dirs:
					os.rmdir(os.path.join(root, name))
					
		if (this.exists(dirname)):
			os.rmdir(dirname)

	#---------------------------------------------------------------------------#
	def system (this, cmd, critical=1):
		res = os.system (cmd)
		if (res != 0) & (critical != 0):
			this.logCritical("[shell system: failed --> " + cmd + "]")
			sys.exit (1)

	#---------------------------------------------------------------------------#
	def runCmd(this, cmd, critical=0):
		this.logDetail("[shell runCmd: " + cmd + "]")
		this.system ("cmd /c " + cmd, critical)

	#---------------------------------------------------------------------------#
	def runExe(this, cmd, critical=0):
		this.logDetail("[shell runExe: " + cmd + "]")
		this.system (cmd, critical)

	#---------------------------------------------------------------------------#
	def cat(this, files_in, file_out):
		file = open (file_out, "w+")
		for name in files_in:
			this.logDetail("[shell append "+name+" to "+file_out+"]")
			for line in open (name, "r").readlines():
				file.write (line)
		file.close()
		
	#---------------------------------------------------------------------------#
	# Retrieve an enviroment variable from the system os.
	def getEnvVar(this, name, default):
		return os.getenv(name, default)
		
	#---------------------------------------------------------------------------#
	# Copies the specified file to a new location.
	def moveFile(this, file_in, file_out, critical=0):
		this.logDetail("[shell move: " + file_in + " to " + file_out + "]")
		try:
			shutil.move(file_in, file_out)
			if (this.isDir(file_out)):
				os.chmod(this.joinPaths(file_out, this.splitPath(file_in)[1]), stat.S_IWRITE)
			else:
				os.chmod(file_out, stat.S_IWRITE)
		except (IOError, os.error), why:
			if (critical):
				this.logCritical("[Can't move %s to %s: %s" % (`file_in`, `file_out`, str(why)) + "]")
				sys.exit (1)
				
	#---------------------------------------------------------------------------#
	# Copies the specified file to a new location.
	def copyFile(this, file_in, file_out, critical=0):
		this.logDetail("[shell copy: " + file_in + " to " + file_out + "]")
		try:
			shutil.copy(file_in, file_out)
			if (this.isDir(file_out)):
				os.chmod(this.joinPaths(file_out, this.splitPath(file_in)[1]), stat.S_IWRITE)
			else:
				os.chmod(file_out, stat.S_IWRITE)
		except (IOError, os.error), why:
			if (critical):
				this.logCritical("[Can't copy %s to %s: %s" % (`file_in`, `file_out`, str(why)) + "]")
				sys.exit (1)
				
	#---------------------------------------------------------------------------#
	def copyFiles(this, filespec, destination, critical=0):
		for filename in glob.glob(filespec):
			this.copyFile(filename, this.joinPaths(destination, this.splitPath(filename)[1]), critical)
			
	#---------------------------------------------------------------------------#
	# Copies a directory and subdirecties to a new location.
	def copyDir(this, source, destination, critical=0):
		this.logDetail("[shell copyDir: " + source + " to " + destination + "]")
		
		# Create the destination if it does not exist
		if (not this.isDir(destination)):
			this.makeAllDirs(destination)
		
		# Retrieve a list of all entries in the directory
		entries = os.listdir(source)
		
		# copy each of the entries in the source_dir to the destination_dir
		for entry in entries:
			source_name = this.joinPaths(source, entry)
			destination_name = this.joinPaths(destination, entry)			
			try:
				if (this.isDir(source_name)):
					this.copyDir(source_name, destination_name)
				else:
					this.copyFile(source_name, destination_name)
			except (IOError, os.error), why:
				if (critical):
					this.logCritical("[Can't copy %s to %s: %s" % (`source`, `destination`, str(why)) + "]")
					sys.exit(1)
	#---------------------------------------------------------------------------#
	# Lists all the files in the specified path with the option to recurse.
	def listFiles(this, path, recurse=0):
		
		files = []
		
		entries = os.listdir(path)
		
		for entry in entries:
			source_name = this.joinPaths(path, entry)
			if (this.isDir(source_name)):
				if (recurse == 1):
					files = files + this.listFiles(source_name, recurse)
			else:
				files.append(source_name)
				
		return files
		
	#---------------------------------------------------------------------------#
	def separator(this):
		return os.sep	
		
	#---------------------------------------------------------------------------#
	
	def joinPaths(this, *paths):	
		return os.path.join(*paths)
		
	#---------------------------------------------------------------------------#
	def absPath(this, path):
		return os.path.abspath(path)
		
	#---------------------------------------------------------------------------#
	def isAbsPath(this, path):
		return os.path.isabs(path)
		
	#---------------------------------------------------------------------------#
	# Compares two file/directory names to one another in a consistent way by
	# using absolute paths.
    #
    # Note: This method uses 'fnmatch.fnmatch', which means that the second path
    # supports simple pattern matching (e.g. wild card characters).  This means
    # that 'path2' can actually refer to a group of files and/or directories.
	def pathNamesAreEqual(this, path1, path2):
		return fnmatch.fnmatch(this.absPath(path1), this.absPath(path2))
	
	#---------------------------------------------------------------------------#
	# Executes a command and returns the stdout as a file object. Should
	# the command not be found, an error is logged to stdout. If the second
	# argument is True, then any error will cause the system to exit with error
	# code 1.
	# The parameter use_legacy_popen3 forces the method to behave as it did
	# prior to RTFW 5.5, which has the potential to deadlock when the output 
	# buffers are full.
	def executeCommand(this, cmd, critical=False, use_legacy_popen3=False, report_errors=True):
		if use_legacy_popen3:
			(stdin, stdout, stderr) = os.popen3(cmd)
			output = FileWrapper(stdout.readlines())
			lines = stderr.readlines()
			returncode = 0
		else:
			process = this.executeCommand2(cmd)
			output = FileWrapper(process.stdout)
			lines = process.stderr
			returncode = process.returncode
		
		if (process.returncode or len(lines) > 0):
			# Remove the line separator from each line because we are going to
			# join the lines and display them as a single error message.
			i = 0
			error_msg = ""
			for line in lines:
				lines[i] = line[:-1]
				i += 1
				
				error_msg = ""
				if process.returncode:
					error_msg += "(exit code %i) " % process.returncode
				if lines:
					error_msg += " ".join(lines)
			
			if (len(lines) == 0):
				error_msg += "(exit code %i) " % process.returncode
			
			if(report_errors):
				this.logCritical("ERROR: %s" % error_msg)

			if (critical):
				sys.exit(1)

		return output

	#---------------------------------------------------------------------------#
	# Executes a command and returns and object with attributes: returncode, 
	# stdout (a list of strings) and stderr (a list of strings).
	# This makes use of a deadlock-safe version of popen3 which avoids the 
	# problem of blocked IO due to the output/error buffers being full by 
	# making use of temp files.
	# (When Python 2.6 or newer is used for the Realtime Framework this can
	# be replaced by using the 'subprocess' module).
	def executeCommand2(this, cmd):
		return Popen3(cmd, capturestderr=True)

	#---------------------------------------------------------------------------#
	# Takes a long path (potentially with spaces) and converts it to the old,
	# short path format (8.3).
	def _get_short(this, longpath):
		dir = win32api.FindFiles(longpath)
		if dir: 
			short = dir[0][-1]
			if not short:
				short = dir[0][-2] # was a true short one
			return short
		return None

	#---------------------------------------------------------------------------#
	# Takes a long path (potentially with spaces) and converts it to the old,
	# short path format (8.3).  Makes a call to _get_short and recomposes the
	# path as 8.3, checking if the path is absolute or relative.
	#
	# Reference: http://mail.python.org/pipermail/python-list/1999-May/002271.html
	#
	def getShortPath(this, fname):

		#
		# Trim the path if it starts with a period, we trim using 2: because
		# our path will likely be like ".\\"
		#
		if fname[0] == ".":
			fname = fname[2:]

		pieces = string.split(string.replace(fname, "/", "\\"), "\\")
		pre = ""

		if not pieces: return ""
		pre = pieces.pop(0)
		if not pre or pre[-1:]==":" : # abs path
			pre = pre + "\\"
			if not pieces: return ""
			first = pieces.pop(0)
		else:  # rel path
			parts = string.split(pre, ":", 1)
			if len(parts) > 1:
				pre = parts[0] + ":"
				first = parts[1]
			else:
				first = pre
				pre = ""
		try:
			oldpath = pre+first
			newpath = pre+this._get_short(oldpath)
			for piece in pieces:
				oldpath = oldpath + "\\" + piece
				newpath = newpath + "\\" + this._get_short(oldpath)
			return newpath
		except TypeError: return ""  # we got none for the short path
		
		
	#---------------------------------------------------------------------------#
	# Writes to the specified file using a callback. The callback must be an
	# object with a __call__ method having no parameters. If the file is 
	# readonly it will be made writeable. If the restore_attributes parameter is 
	# set to False, attributes will not be restored after the file is written.
	def writeToFile(this, file_builder, filename, restore_attributes=True):
		if (filename is None or len(filename) == 0):
			this.logCritical("ERROR: Filename must be specified to write to file.")
			
		if (file_builder is None):
			this.logCritical("ERROR: File builder must be specified to write to file.")
	
		# Set up the output directory. Create it if it doesn't exist.
		this.makeAllDirs(this.splitPath(filename)[0])
	
		this.log("Writing to file: %s" % filename)
		
		attributes_changed = False
		
		# If the file exists, ensure it is writeable. The file could be read-only as a
		# result of being under version control. This is accomplished by obtaining the 
		# current attributes and then removing the read-only flag (preserving other 
		# file attributes such as archive or system).
		if (this.exists(filename)):
			this.log("File exists and will be overwritten ...")
			original_attributes = win32api.GetFileAttributes(filename)
			if ((original_attributes & win32con.FILE_ATTRIBUTE_READONLY) == win32con.FILE_ATTRIBUTE_READONLY):
				this.log("File is read-only, clearing flag ...")
				win32api.SetFileAttributes(filename, (original_attributes & ~win32con.FILE_ATTRIBUTE_READONLY))
				attributes_changed = True
		
		# Call the object that will perform the actual writing.
		# This will call back into the calling code and allow for 
		# cutom file builders that will differ depending on the 
		# file contents required.
		file_builder()
				
		# If file attributes were changed and they must be restored to their original, set them back
		if attributes_changed and restore_attributes:
			this.log("Restoring read-only flag ...")
			win32api.SetFileAttributes(filename, original_attributes)

#---------------------------------------------------------------------------#
class FileWrapper(file):
    def __init__(this, lines):
        this.lines = lines
    def readlines(this):
        return this.lines

#---------------------------------------------------------------------------#
class Popen3:
	"""
	This is a deadlock-safe version of popen that returns an object with
	returncode, stdout (a list of strings) and stderr (a list of strings).
	Example: print Popen3('grep spam','\n\nhere spam\n\n').stdout
	"""
	def __init__(self,command,input=None,capturestderr=None):
		outfile=tempfile.mktemp()
		command="( %s ) > %s" % (command,outfile)
		if input:
			infile=tempfile.mktemp()
			open(infile,"w").write(input)
			command=command+" <"+infile
		if capturestderr:
			errfile=tempfile.mktemp()
			command=command+" 2>"+errfile
		self.returncode=os.system(command) >> 8
		self.stdout=open(outfile,"r").readlines()
		os.remove(outfile)
		if input:
			os.remove(infile)
		if capturestderr:
			self.stderr=open(errfile,"r").readlines()
			os.remove(errfile)
