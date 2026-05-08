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

import glob
import os
import os.path
import string
import time


print ''
print 'This program runs a SQL build operation on all patch configurations found in the local dir!'
print 'Normally it will be placed inside <appdepotdir>/patches/config, for example for RTFW 5.2.patches'
print 'it might be <p4ws_dir>\realtime_5_2_patches\\patches\\config'
print ''
print 'The patch framework''s dependency checker needs the collated SQL output from previous patches'
print 'to work. This program saves the trouble of doing that setup operation manually.  This step'
print 'only needs to be done once.'
print ''
print 'A report on the success or failure will be printed at the end.'
print ''
print '---------------------------------------------------------------------------------------------'
print ''

patches_with_build_errors = {}

build_start_time = time.time()

patch_dirs = glob.glob('Patch*')
for patch_dir in patch_dirs:
	if os.path.isdir(patch_dir):
		build_file_name = patch_dir + os.path.sep + 'build.py'
		
		print '==================Running patch build in directory ' + patch_dir
		current_dir = os.getcwd()
		os.chdir(patch_dir)
		
		#os.system("python build.py")
		output = os.popen("python build.py sql", 'rw')
		while True:
			line = output.readline()
			if line == '':
				break
				
			if string.find(string.upper(line), 'BUILD FAILED') != -1:
				print 'ERROR!!!!'
				patches_with_build_errors[patch_dir] = patch_dir
			#print '.',
			
			print '    >>> ',line,
		#print 'done reading output'
		
		os.chdir(current_dir)
		
print '---------------------------------------------------------------------------------------------'
build_end_time = time.time()
elapsed_time = build_end_time - build_start_time
print "Overall build operations completed in %.0f seconds." % (elapsed_time)
print ''
print '======================='
print '=== OVERALL RESULT: ==='
print '======================='

if len(patches_with_build_errors.keys()) > 0:
	print 'Some patches FAILED to build...'
	print ''
	for patch_dir in patches_with_build_errors.keys():
		print '   * ',patch_dir
	print ''
else:
	print 'ALL built SUCCESSFULLY.'	

