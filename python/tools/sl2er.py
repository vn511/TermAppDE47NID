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
import string
import re

def newEvent():
	return \
		{
			"EventId" 					: [],
			"EventName"					: [],
			"Categories"				: [],
			"SupportInterfaces"		: [],
			"Message" 					: [],
			"Parameters"				: [],
			"Action" 					: [],
			"Description" 				: []
		}

def writeEvent(file,  event):
	file.write(string.join(event["EventId"], "\n")+"\n")
	file.write(string.join(event["EventName"], "\n")+"\n")
	file.write(string.join(event["Categories"], "\n")+"\n")
	file.write(string.join(event["SupportInterfaces"], "\n")+"\n")
	file.write(string.join(event["Message"], "\n")+"\n")
	if len(event["Description"]) > 0:
		file.write(string.join(event["Description"], "\n")+"\n")
	else:
		file.write("Description			=	Unspecified\n")
	if len(event["Action"]) > 0:
		file.write(string.join(event["Action"], "\n")+"\n")
	else:
		file.write("Action				=	Unspecified\n")
	file.write(string.join(event["Parameters"], "\n")+"\n")
	file.write(string.join(["","",""], "\n")+"\n")
	file.write("#----------------------------------------------------------------\n\n")
						
def formatSymName(name):
	parts = string.split(name, "_")
	newname = ""
	for part in parts:
		sep = ""
		try:
			if str(int(part)) == part:
				sep = "_"
		except:
			sep = ""
		newname = newname + sep + string.capitalize(part)
	return newname
							
def mapSeverity(severity):
	if severity == "Information":
		return "Informational"
	elif severity == "Suspect":
		return "Warning"
	elif severity == "Critical":
		return "Error"
		
def mapCategory(category):
	if category == "General":
		return "GeneralSupportTeam"
	elif category == "Media":
		return "MediaSupportTeam"
	elif category == "Supplies":
		return "SuppliesSupportTeam"
	elif category == "Security":
		return "SecuritySupportTeam"

#=============================================================================

try:
	f = open(sys.argv[1], "r")
except:
	print "Usage: sl2er <.sl file> [outfile]"
	print "Output is to outfile if present, otherwise to stdout"
	sys.exit(0)						
	
if len(sys.argv) >= 3:
	outfile = open(sys.argv[2], "w")
else:
	outfile = sys.stdout
		
capture_msg = 0
cur_event = newEvent()
write_event = 0
while 1:
	line = f.readline()
	if line == "":
		break
	
	if write_event == 1:
		writeEvent(outfile, cur_event)
		write_event = 0
		cur_event = newEvent()
	
	if string.find(line, "@description") != -1:
		wk = []
		while 1:
			line = f.readline()
			if line[0:2] == ";@" or line[0:3] == ";*/":
				break
			if line == ";\n":
				continue
			wk.append(string.lstrip(line[1:-1]))
		cur_event["Description"].append("Description			=	"+string.join(wk, "\n							"))
		
	if string.find(line, "@action") != -1:
		wk = []
		while 1:
			line = f.readline()
			if line[0:2] == ";@" or line[0:3] == ";*/":
				break
			if line == ";\n":
				continue
			wk.append(string.lstrip(line[1:-1]))
		cur_event["Action"].append("Action				=	"+string.join(wk, "\n							"))
		
	if string.find(line, "@parameters") != -1:
		wk = []
		while 1:
			line = f.readline()				
			if line[0:2] == ";@" or line[0:3] == ";*/":
				break
			if line == ";\n":
				continue			
			m = re.compile("%(\d+):\s*(.*)$").search(line) 
			if m is not None:
				num = m.group(1)
				num_minus_1 = str(int(num)-1)
				cur_event["Parameters"].append("Parameter"+num+"			=	Detail["+num_minus_1+"]: "+m.group(2))
			else:	
				cur_event["Parameters"].append("							"+line[2:-1])
		
		#cur_event["Parameters"].append("Parameter"+num+"			=	"+string.join(wk, "\n							"))
		#cur_event["Parameters"] = string.join(wk, "\n")

	if line == ".\n":
		capture_msg = 0
		write_event = 1
		continue
		
	if line[0:29] == ";/*--------------------------" or \
		line[0:10] == ";---------":
		continue;
				
	if string.find(line, "Language=") != -1:
		continue

	if string.find(line, "Category=") != -1:
		m = re.compile("Category\s*=\s*(\S+)").search(line)
		cur_event["Categories"][0] += ", " + mapCategory(m.group(1))
		continue
		
	if string.find(line, "EventId=") != -1:
		m = re.compile("EventId\s*=\s*(\S+)").search(line)
		cur_event["EventId"].append("EventId				=	"+m.group(1))

	if string.find(line, "Severity=") != -1:
		m = re.compile("Severity\s*=\s*(\S+)").search(line)
		cur_event["Categories"].append("Categories			=	"+mapSeverity(m.group(1))+", OperationalIssue")

	if string.find(line, "SymbolicName=") != -1:
		m = re.compile("SymbolicName\s*=\s*(\S+)").search(line)
		cur_event["EventName"].append("EventName			=	"+formatSymName(m.group(1)))

	if string.find(line, "Interface=") != -1:
		m = re.compile("Interface\s*=\s*(.*)\n").search(line)
		cur_event["SupportInterfaces"].append("SupportInterfaces	=	"+m.group(1))

	if string.find(line, "Message=") != -1:
		capture_msg = 1
		m = re.compile("Message\s*=\s*(.*)\n").search(line)
		cur_event["Message"].append("Message				=	"+m.group(1))
		continue
				
	if capture_msg > 0:
		cur_event["Message"].append("							"+line[0:-1])

if len(cur_event["EventId"]) > 0:
	writeEvent(outfile, cur_event)	