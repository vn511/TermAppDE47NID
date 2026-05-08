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

import os, select, socket, string, sys, time, types, whrandom, regex, re 
import dbi, odbc	# ODBC modules
import thread, Queue, win32event, win32evtlog, win32evtlogutil, win32con, winerror, traceback # additions for EventLog monitoring

global COMPUTERNAME
COMPUTERNAME = os.environ["COMPUTERNAME"]

global eventlog_queue, EVENTLOG_FS, EVENTLOG_MSG_TYPE, TRAN_MGR, SYMBOLIC_NAME_UNKNOWN
eventlog_queue				= Queue.Queue(0)			# create queue (of infinite size)
EVENTLOG_FS					= '\x1c'						# designated field separator
EVENTLOG_MSG_TYPE			= "eventlog"				# text for eventlog messages
TRAN_MGR						= "Transaction Manager"	# text for TM as event log source (to reduce typos in test cases)
SYMBOLIC_NAME_UNKNOWN	= "<symbolic name unknown>"

global LUHN_SEQ, seq_counters
LUHN_SEQ     = ( 0, 2, 4, 6, 8, 1, 3, 5, 7, 9 )
seq_counters = {}

#==============================================================================

default_template = [ \
{ # field      |format      |fixed/var |length  |VAR   |length packing |field packing
	"FORMAT":	"BITMAP",																				# message format
	"0":			("n",					"",	4,			"",				"NONE",		"NONE"),	# message type
	"2":			("n",					"..",	19,		"LLVAR",			"NONE",		"NONE"),
	"3":			("n",					"",	6,			"",				"NONE",		"NONE"),
	"4":			("n",					"",	12,		"",				"NONE",		"NONE"),
	"5":			("n",					"",	12,		"",				"NONE",		"NONE"),
	"7":			("MMDDhhmmss",		"",	10,		"",				"NONE",		"NONE"),
	"9":			("n",					"",	8,			"",				"NONE",		"NONE"),
	"11":			("n",					"",	6,			"",				"NONE",		"NONE"),
	"12":			("hhmmss",			"",	6,			"",				"NONE",		"NONE"),
	"13":			("MMDD",				"",	4,			"",				"NONE",		"NONE"),
	"14":			("YYMM",				"",	4,			"",				"NONE",		"NONE"),
	"15":			("MMDD",				"",	4,			"",				"NONE",		"NONE"),
	"16":			("MMDD",				"",	4,			"",				"NONE",		"NONE"),
	"18":			("n",					"",	4,			"",				"NONE",		"NONE"),
	"22":			("n",					"",	3,			"",				"NONE",		"NONE"),
	"23":			("n",					"",	3,			"",				"NONE",		"NONE"),
	"25":			("n",					"",	2,			"",				"NONE",		"NONE"),
	"26":			("n",					"",	2,			"",				"NONE",		"NONE"),
	"27":			("n",					"",	1,			"",				"NONE",		"NONE"),
	"28":			("x+n",				"",	9,			"",				"NONE",		"NONE"),
	"29":			("x+n",				"",	9,			"",				"NONE",		"NONE"),
	"30":			("x+n",				"",	9,			"",				"NONE",		"NONE"),
	"31":			("x+n",				"",	9,			"",				"NONE",		"NONE"),
	"32":			("n",					"..",	11,		"LLVAR",			"NONE",		"NONE"),
	"33":			("n",					"..",	11,		"LLVAR",			"NONE",		"NONE"),
	"35":			("z",					"..",	37,		"LLVAR",			"NONE",		"NONE"),
	"37":			("an",				"",	12,		"",				"NONE",		"NONE"),
	"38":			("anp",				"",	6,			"",				"NONE",		"NONE"),
	"39":			("n",					"",	2,			"",				"NONE",		"NONE"),
	"40":			("n",					"",	3,			"",				"NONE",		"NONE"),
	"41":			("ans",				"",	8,			"",				"NONE",		"NONE"),
	"42":			("ans",				"",	15,		"",				"NONE",		"NONE"),
	"43":			("ans",				"",	40,		"",				"NONE",		"NONE"),
	"44":			("ans",				"..",	25,		"LLVAR",			"NONE",		"NONE"),
	"45":			("ans",				"..",	76,		"LLVAR",			"NONE",		"NONE"),
	"48":			("struct",			"..",	999,		"LLLVAR",		"NONE",		"NONE"),
	"49":			("n",					"",	3,			"",				"NONE",		"NONE"),
	"50":			("n",					"",	3,			"",				"NONE",		"NONE"),
	"52":			("b",					"",	8,			"",				"NONE",		"NONE"),
	"53":			("b",					"",	48,		"",				"NONE",		"NONE"),
	"54":			("an",				"..",	120,		"LLLVAR",		"NONE",		"NONE"),
	"56":			("n",					"",	4,			"LLLVAR",		"NONE",		"NONE"),
	"57":			("n",					"",	3,			"LLLVAR",		"NONE",		"NONE"),
	"58":			("n",					"..",	11,		"LLLVAR",		"NONE",		"NONE"),
	"59":			("ans",				"..",	255,		"LLLVAR",		"NONE",		"NONE"),
	"66":			("n",					"",	1,			"",				"NONE",		"NONE"),
	"67":			("n",					"",	2,			"",				"NONE",		"NONE"),
	"70":			("n",					"",	3,			"",				"NONE",		"NONE"),
	"74":			("n",					"",	10,		"",				"NONE",		"NONE"),
	"75":			("n",					"",	10,		"",				"NONE",		"NONE"),
	"76":			("n",					"",	10,		"",				"NONE",		"NONE"),
	"77":			("n",					"",	10,		"",				"NONE",		"NONE"),
	"78":			("n",					"",	10,		"",				"NONE",		"NONE"),
	"79":			("n",					"",	10,		"",				"NONE",		"NONE"),
	"80":			("n",					"",	10,		"",				"NONE",		"NONE"),
	"81":			("n",					"",	10,		"",				"NONE",		"NONE"),
	"82":			("n",					"",	12,		"",				"NONE",		"NONE"),
	"83":			("n",					"",	12,		"",				"NONE",		"NONE"),
	"84":			("n",					"",	12,		"",				"NONE",		"NONE"),
	"85":			("n",					"",	12,		"",				"NONE",		"NONE"),
	"86":			("n",					"",	16,		"",				"NONE",		"NONE"),
	"87":			("n",					"",	16,		"",				"NONE",		"NONE"),
	"88":			("n",					"",	16,		"",				"NONE",		"NONE"),
	"89":			("n",					"",	16,		"",				"NONE",		"NONE"),
	"90":			("n",					"",	42,		"",				"NONE",		"NONE"),
	"91":			("an",				"",	1,			"",				"NONE",		"NONE"),
	"95":			("an",				"",	42,		"",				"NONE",		"NONE"),
	"97":			("x+n",				"",	17,		"",				"NONE",		"NONE"),
	"98":			("ans",				"",	25,		"",				"NONE",		"NONE"),
	"100":		("n",					"..",	11,		"LLVAR",			"NONE",		"NONE"),
	"101":		("ans",				"..",	17,		"LLVAR",			"NONE",		"NONE"),
	"102":		("ans",				"..",	28,		"LLVAR",			"NONE",		"NONE"),
	"103":		("ans",				"..",	28,		"LLVAR",			"NONE",		"NONE"),
	"118":		("n",					"",	10,		"LLLVAR",		"NONE",		"NONE"),
	"119":		("n",					"",	10,		"LLLVAR",		"NONE",		"NONE"),
	"123":		("an",				"",	15,		"LLLVAR",		"NONE",		"NONE"),
	"127":		("BITMAP",			"..",	999999,	"LLLLLLVAR",	"NONE",		"NONE"),
	"127.2":		("ans",				"..",	32,		"LLVAR",			"NONE",		"NONE"),
	"127.3":		("ans",				"",	48,		"",				"NONE",		"NONE"),
	"127.4":		("ans",				"",	22,		"",				"NONE",		"NONE"),
	"127.5":		("ans",				"",	73,		"",				"NONE",		"NONE"),
	"127.6":		("n",					"",	2,			"",				"NONE",		"NONE"),
	"127.7":		("ans",				"..",	50,		"LLVAR",			"NONE",		"NONE"),
	"127.8":		("ans",				"..",	128,		"LLLVAR",		"NONE",		"NONE"),
	"127.9":		("ans",				"..",	999,		"LLLVAR",		"NONE",		"NONE"),
	"127.10":	("n",					"",	3,			"",				"NONE",		"NONE"),
	"127.11":	("ans",				"..",	32,		"LLVAR",			"NONE",		"NONE"),
	"127.12":	("ans",				"..",	25,		"LLVAR",			"NONE",		"NONE"),
	"127.13":	("ans",				"",	17,		"",				"NONE",		"NONE"),
	"127.14":	("ans",				"",	8,			"",				"NONE",		"NONE"),
	"127.15":	("ans",				"..",	29,		"LLVAR",			"NONE",		"NONE"),
	"127.16":	("ans",				"",	1,			"",				"NONE",		"NONE"),
	"127.17":	("ans",				"..",	50,		"LLVAR",			"NONE",		"NONE"),
	"127.18":	("ans",				"..",	50,		"LLVAR",			"NONE",		"NONE"),
	"127.19":	("ans",				"",	31,		"",				"NONE",		"NONE"),
	"127.20":	("CCYYMMDD",		"",	8,			"",				"NONE",		"NONE"),
	"127.21":	("ans",				"..",	12,		"LLVAR",			"NONE",		"NONE"),
	"127.22":	("ans",				"..",	99999,	"LLLLLVAR",		"NONE",		"NONE"),
	"127.23":	("ans",				"",	253,		"",				"NONE",		"NONE"),
	"127.24":	("ans",				"..",	28,		"LLVAR",			"NONE",		"NONE"),
	"127.25":	("struct",			"..",	8000,		"LLLLVAR",		"NONE",		"NONE"),
	"127.26":	("ans",				"..",	20,		"LLVAR",			"NONE",		"NONE"),
	"127.27":	("ans",				"",	1,			"",				"NONE",		"NONE"),
	"127.28":	("n",					"",	4,			"",				"NONE",		"NONE"),
	"127.29":	("b",					"",	40,		"",				"NONE",		"NONE"),
	"127.30":	("ans",				"",	1,			"",				"NONE",		"NONE"),
	"127.31":	("ans",				"..",	11,		"LLVAR",			"NONE",		"NONE"),
	"127.32":	("b",					"..",	33,		"LLVAR",			"NONE",		"NONE"),
	"127.33":	("n",					"",	4,			"",				"NONE",		"NONE"),
	"127.34":	("n",					"",	2,			"",				"NONE",		"NONE"),
	"127.35":	("ans",				"..",	11,		"LLVAR",			"NONE",		"NONE"),
	"127.36":	("ans",				"..",	25,		"LLVAR",			"NONE",		"NONE"),
	"127.37":	("an",				"..",	4,			"",				"NONE",		"NONE"),
	"127.38":	("an",				"..",	99,		"LLVAR",			"NONE",		"NONE"),
	"127.39":	("an",				"..",	2,			"",				"NONE",		"NONE"),
	"127.40":	("ans",				"..",	512,		"",				"NONE",		"NONE"),
	"127.41":	("ans",				"..",	99,		"LLVAR",			"NONE",		"NONE"),
	"127.42":	("n",					"..",	10,		"LLVAR",			"NONE",		"NONE"),
}]

#==============================================================================

### NOTE: when/if overriding field 0 of eventlog ("eventlog.XXX.0"),
###       ensure that field 0 is the LAST one overridden since this is
###       the value used by the testengine to find the other fields to override
###       (or use the new value thereafter)
###       e.g.
###				("eventlog.BBB.11",		"<new value for field 11>"),
###				("eventlog.BBB.0",		"10000"),   etc etc
###       or:
###				("eventlog.BBB.0",		"10000"),   etc etc
###				("eventlog.10000.11",	"<new value for field 11>"),
###
###
### NOTE: Postilion 4.0 SP4 introduced multiple messages.dll's per application
###       in the registry... the Python EventLog interface doesn't like this
###		 which prevents it from finding/expanding the complete message texts.

eventlog_template = [ \
{ # field  		|format      |fixed/var|length|VAR |length packing|field packing
   "FORMAT"	:   "STREAM",
   "0"		:	("C:1",			"..",    5,    "FS:1C", "NONE",     "NONE"),# pseudo-msg-type = event-id ... SEE NOTE ABOVE
   "1"		:	("n",				"..",    5,    "FS:1C", "NONE",     "NONE"),# event id (numeric)
   "2"		:	("ans",			"..",    99,   "FS:1C", "NONE",     "NONE"),# event id (symbolic name)
   "3"		:	("ans",			"..",    10,	"FS:1C", "NONE",     "NONE"),# type (severity)
   "4"		:	("ans",			"..",    20,   "FS:1C", "NONE",     "NONE"),# event source name e.g. "Transaction Manager", "LinkLis5"
   "5"		:	("ans",			"",    	19,   "FS:1C", "NONE",     "NONE"),# timestamp
   "11"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert1  (abitrary length insertion string)
   "12"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert2  (binary since it can contain linefeeds etc, e.g. during stack dump)
   "13"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert3
   "14"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert4
   "15"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert5
   "16"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert6
   "17"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert7
   "18"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert8
   "19"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert9
   "20"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert10
   "21"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert11
   "22"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert12
   "23"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert13
   "24"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert14
   "25"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert15
   "26"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert16
   "27"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert17
   "28"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert18
   "29"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# insert19
   "30"		:	("ans",			"..",    3,    "FS:1C", "NONE",     "NONE"),# data present "YES"/"NO"
   "40"		:	("b",				"..",    9999, "FS:1C", "NONE",     "NONE"),# message with insertions (binary since it normally includes CR/LF at end)
}]

#------------------------------------------------------------------------------

ascii_to_ebcdic = \
[
	0x00, 0x01, 0x02, 0x03, 0x37, 0x2d, 0x2e, 0x2f, 0x16, 0x05, 0x25, 0x0b, 0x0c,
	0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 0x3c, 0x3d, 0x32, 0x26, 0x18, 0x19,
	0x3f, 0x27, 0x1c, 0x1d, 0x1e, 0x1f, 0x40, 0x5a, 0x7f, 0x7b, 0x5b, 0x6c, 0x50,
	0x7d, 0x4d, 0x5d, 0x5c, 0x4e, 0x6b, 0x60, 0x4b, 0x61, 0xf0, 0xf1, 0xf2, 0xf3,
	0xf4, 0xf5, 0xf6, 0xf7, 0xf8, 0xf9, 0x7a, 0x5e, 0x4c, 0x7e, 0x6e, 0x6f, 0x7c,
	0xc1, 0xc2, 0xc3, 0xc4, 0xc5, 0xc6, 0xc7, 0xc8, 0xc9, 0xd1, 0xd2, 0xd3, 0xd4,
	0xd5, 0xd6, 0xd7, 0xd8, 0xd9, 0xe2, 0xe3, 0xe4, 0xe5, 0xe6, 0xe7, 0xe8, 0xe9,
	0xad, 0xe0, 0xbd, 0x5f, 0x6d, 0x79, 0x81, 0x82, 0x83, 0x84, 0x85, 0x86, 0x87,
	0x88, 0x89, 0x91, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99, 0xa2, 0xa3,
	0xa4, 0xa5, 0xa6, 0xa7, 0xa8, 0xa9, 0xc0, 0x4f, 0xd0, 0xa1, 0x07, 0x20, 0x21,
	0x22, 0x23, 0x24, 0x15, 0x06, 0x17, 0x28, 0x29, 0x2a, 0x2b, 0x2c, 0x09, 0x0a,
	0x1b, 0x30, 0x31, 0x1a, 0x33, 0x34, 0x35, 0x36, 0x08, 0x38, 0x39, 0x3a, 0x3b,
	0x04, 0x14, 0x3e, 0xff, 0x41, 0xaa, 0x4a, 0xb1, 0x9f, 0xb2, 0x6a, 0xb5, 0xbb,
	0xb4, 0x9a, 0x8a, 0xb0, 0xca, 0xaf, 0xbc, 0x90, 0x8f, 0xea, 0xfa, 0xbe, 0xa0,
	0xb6, 0xb3, 0x9d, 0xda, 0x9b, 0x8b, 0xb7, 0xb8, 0xb9, 0xab, 0x64, 0x65, 0x62,
	0x66, 0x63, 0x67, 0x9e, 0x68, 0x74, 0x71, 0x72, 0x73, 0x78, 0x75, 0x76, 0x77,
	0xac, 0x69, 0xed, 0xee, 0xeb, 0xef, 0xec, 0xbf, 0x80, 0xfd, 0xfe, 0xfb, 0xfc,
	0xba, 0xae, 0x59, 0x44, 0x45, 0x42, 0x46, 0x43, 0x47, 0x9c, 0x48, 0x54, 0x51,
	0x52, 0x53, 0x58, 0x55, 0x56, 0x57, 0x8c, 0x49, 0xcd, 0xce, 0xcb, 0xcf, 0xcc,
	0xe1, 0x70, 0xdd, 0xde, 0xdb, 0xdc, 0x8d, 0x8e, 0xdf,
]

ebcdic_to_ascii = \
[
	0x00, 0x01, 0x02, 0x03, 0x9c, 0x09, 0x86, 0x7f, 0x97, 0x8d, 0x8e, 0x0b, 0x0c,
	0x0d, 0x0e, 0x0f, 0x10, 0x11, 0x12, 0x13, 0x9d, 0x85, 0x08, 0x87, 0x18, 0x19,
	0x92, 0x8f, 0x1c, 0x1d, 0x1e, 0x1f, 0x80, 0x81, 0x82, 0x83, 0x84, 0x0a, 0x17,
	0x1b, 0x88, 0x89, 0x8a, 0x8b, 0x8c, 0x05, 0x06, 0x07, 0x90, 0x91, 0x16, 0x93,
	0x94, 0x95, 0x96, 0x04, 0x98, 0x99, 0x9a, 0x9b, 0x14, 0x15, 0x9e, 0x1a, 0x20,
	0xa0, 0xe2, 0xe4, 0xe0, 0xe1, 0xe3, 0xe5, 0xe7, 0xf1, 0xa2, 0x2e, 0x3c, 0x28,
	0x2b, 0x7c, 0x26, 0xe9, 0xea, 0xeb, 0xe8, 0xed, 0xee, 0xef, 0xec, 0xdf, 0x21,
	0x24, 0x2a, 0x29, 0x3b, 0x5e, 0x2d, 0x2f, 0xc2, 0xc4, 0xc0, 0xc1, 0xc3, 0xc5,
	0xc7, 0xd1, 0xa6, 0x2c, 0x25, 0x5f, 0x3e, 0x3f, 0xf8, 0xc9, 0xca, 0xcb, 0xc8,
	0xcd, 0xce, 0xcf, 0xcc, 0x60, 0x3a, 0x23, 0x40, 0x27, 0x3d, 0x22, 0xd8, 0x61,
	0x62, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69, 0xab, 0xbb, 0xf0, 0xfd, 0xfe,
	0xb1, 0xb0, 0x6a, 0x6b, 0x6c, 0x6d, 0x6e, 0x6f, 0x70, 0x71, 0x72, 0xaa, 0xba,
	0xe6, 0xb8, 0xc6, 0xa4, 0xb5, 0x7e, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79,
	0x7a, 0xa1, 0xbf, 0xd0, 0x5b, 0xde, 0xae, 0xac, 0xa3, 0xa5, 0xb7, 0xa9, 0xa7,
	0xb6, 0xbc, 0xbd, 0xbe, 0xdd, 0xa8, 0xaf, 0x5d, 0xb4, 0xd7, 0x7b, 0x41, 0x42,
	0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0xad, 0xf4, 0xf6, 0xf2, 0xf3, 0xf5,
	0x7d, 0x4a, 0x4b, 0x4c, 0x4d, 0x4e, 0x4f, 0x50, 0x51, 0x52, 0xb9, 0xfb, 0xfc,
	0xf9, 0xfa, 0xff, 0x5c, 0xf7, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5a,
	0xb2, 0xd4, 0xd6, 0xd2, 0xd3, 0xd5, 0x30, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36,
	0x37, 0x38, 0x39, 0xb3, 0xdb, 0xdc, 0xd9, 0xda, 0x00,
]

#==============================================================================
#
# TCP is a stream-based protocol which does not support message boundaries.
# In Postilion we prepend a 2-byte, unsigned, big endian integer to the front
# of each TCP message transmitted. We also support prepending a 4-byte INETCO
# header (1st two bytes the same as the Postilion header, 2nd two bytes = 0x0020).
# The peer entity which receives the data, must wait until a complete message
# is received before processing any portion of the message. GetMsg retrieves
# a message from a data buffer, PutMsg creates a data buffer from a message.
#
#------------------------------------------------------------------------------

disconnected = "Disconnected"	# define exception

#------------------------------------------------------------------------------

def GetMsg (data, header_type):
#
# Inspect the header of the data stream and determine if a complete message
# is contained in the data stream. If a complete message is found, remove
# it from the head of the buffer and return the tuple (buffer, message).
#    header_type of 0 indicates 2-byte Postilion header
#    header_type of 1 indicates 4-byte INETCO header
#
	m = len (data)
	if header_type == 1:	# INETCO header
		if m < 4:
			return (data, "")
		n = (256 * ord (data[0])) + ord (data[1])
		if m >= n + 4:
			return (data[n+4:], data[4:n+4])
	else:	# Postilion header
		if m < 2:
			return (data, "")
		n = (256 * ord (data[0])) + ord (data[1])
		if m >= n + 2:
			return (data[n+2:], data[2:n+2])
	return (data, "")

#------------------------------------------------------------------------------

def PutMsg (data, header_type):
#
# Prepend the length indicator to the message in order to create a data buffer.
#    header_type of 0 indicates 2-byte Postilion header
#    header_type of 1 indicates 4-byte INETCO header
#
	n = len (data)
	if header_type == 1:	# INETCO header
		data = chr (n / 256) + chr (n % 256) + chr (0x00) + chr (0x20) + data
	else:	# Postilion header
		data = chr (n / 256) + chr (n % 256) + data
	return data

#------------------------------------------------------------------------------

def WaitForMsg (buf, connection, timeout, header_type):
	start = time.time()
	msg = ""
	buf, msg = GetMsg (buf, header_type)
	while (len (msg) == 0) and ((timeout == 0) or (time.time() - start < timeout)):
		r, w, e = select.select ([connection], [], [], 0)	# check if readable
		try:
			t = connection.recv (1024)
		except socket.error, error_detail:
			if error_detail[0] == 10054:		# connection reset by peer
				raise disconnected
			elif error_detail[0] == 10035:	# would block
				time.sleep(1)
				pass
			else:
				raise socket.error, error_detail
		else:
			if (len (r) > 0) and (len (t) == 0):
				raise disconnected	# if readable, but no data, other side probably disconnected
			buf = buf + t
			buf, msg = GetMsg (buf, header_type)
		if timeout == 0:
			break
	return (buf, msg)

#------------------------------------------------------------------------------

def SendMsg (msg, connection, header_type):
	try:
		connection.send (PutMsg (msg, header_type))
	except socket.error, error_detail:
		if error_detail[0] == 10054:	# connection reset by peer
			raise disconnected
		else:
			raise socket.error, error_detail

#==============================================================================

def AsciiToBcd (ascii):
	if (len (ascii) % 2) <> 0:									# odd number of digits
		ascii = string.zfill (ascii, len (ascii) + 1)	# add 0 to the left

	bcd = ""
	for i in range (0, len (ascii)):
		if (ord (ascii[i]) < 0x30) or (ord (ascii[i]) > 0x39):
			if (ord (ascii[i]) == 0x41 or ord (ascii[i]) == 0x61 ):
				digit = 0x0A
			elif (ord (ascii[i]) == 0x42 or ord (ascii[i]) == 0x62 ):
				digit = 0x0B
			elif (ord (ascii[i]) == 0x43 or ord (ascii[i]) == 0x63 ):
				digit = 0x0C
			elif (ord (ascii[i]) == 0x44 or ord (ascii[i]) == 0x64 ):
				digit = 0x0D
			elif (ord (ascii[i]) == 0x45 or ord (ascii[i]) == 0x65 ):
				digit = 0x0E
			elif (ord (ascii[i]) == 0x46 or ord (ascii[i]) == 0x66 ):
				digit = 0x0F
			elif (ord (ascii[i]) == 0x3D):
				digit = 0x0D
			else:
				digit = 0x0F
		else:
			digit = string.atoi (ascii[i])

		if (i % 2) == 0:
			bcd_byte = (digit << 4)
		else:
			bcd_byte = (bcd_byte & 0xF0) | digit
			bcd = bcd + chr (bcd_byte)
	return bcd

#------------------------------------------------------------------------------

def AsciiToBcdF (ascii):
	if (len (ascii) % 2) <> 0:	# odd number of digits
		ascii = ascii + "F"		# add F to the right

	bcd = ""
	for i in range (0, len (ascii)):
		if (ord (ascii[i]) < 0x30) or (ord (ascii[i]) > 0x39):
			if (ord (ascii[i]) == 0x41 or ord (ascii[i]) == 0x61 ):
				digit = 0x0A
			elif (ord (ascii[i]) == 0x42 or ord (ascii[i]) == 0x62 ):
				digit = 0x0B
			elif (ord (ascii[i]) == 0x43 or ord (ascii[i]) == 0x63 ):
				digit = 0x0C
			elif (ord (ascii[i]) == 0x44 or ord (ascii[i]) == 0x64 ):
				digit = 0x0D
			elif (ord (ascii[i]) == 0x45 or ord (ascii[i]) == 0x65 ):
				digit = 0x0E
			elif (ord (ascii[i]) == 0x46 or ord (ascii[i]) == 0x66 ):
				digit = 0x0F
			elif (ord (ascii[i]) == 0x3D):
				digit = 0x0D
			else:
				digit = 0x0F
		else:
			digit = string.atoi (ascii[i])

		if (i % 2) == 0:
			bcd_byte = (digit << 4)
		else:
			bcd_byte = (bcd_byte & 0xF0) | digit
			bcd = bcd + chr (bcd_byte)

	return bcd

#------------------------------------------------------------------------------

def BcdToAscii (bcd):
	ascii = ""
	for bcd_byte in bcd:
		x = ((ord (bcd_byte) >> 4) & 0x0F)
		
		if x >= 10:
			ascii = ascii + chr (x + 0x37)
		else:
			ascii = ascii + chr (x + 0x30)

		x = (ord (bcd_byte) & 0x0F)
		if x >= 10:
			ascii = ascii + chr (x + 0x37)
		else:
			ascii = ascii + chr (x + 0x30)

	return ascii

#------------------------------------------------------------------------------

def BcdFToAscii (bcd):
	ascii = ""
	for bcd_byte in bcd:
		ascii = ascii + chr (((ord (bcd_byte) >> 4) & 0x0F) + 0x30)
		ascii = ascii + chr ((ord (bcd_byte) & 0x0F) + 0x30)

	if ascii[-1] == "?":
		ascii = ascii[:-1]	# remove F at end

	return ascii

#------------------------------------------------------------------------------

def BinToHexAscii (bin):
	hex_ascii = ""
	for bin_byte in bin:
		hex_digit = (ord (bin_byte) >> 4) & 0x0F
		if hex_digit > 9:
			hex_ascii = hex_ascii + chr (hex_digit - 0x0A + 0x41)
		else:
			hex_ascii = hex_ascii + chr (hex_digit + 0x30)

		hex_digit = ord (bin_byte) & 0x0F
		if hex_digit > 9:
			hex_ascii = hex_ascii + chr (hex_digit - 0x0A + 0x41)
		else:
			hex_ascii = hex_ascii + chr (hex_digit + 0x30)

	return hex_ascii

#------------------------------------------------------------------------------

def HexAsciiToBin (hex_ascii):
	if (len (hex_ascii) % 2) <> 0:	# odd number of digits
		hex_ascii = string.zfill (hex_ascii, len (hex_ascii) + 1)

	bin = ""
	for i in range (0, len (hex_ascii)):
		hex_ascii_byte = ord (hex_ascii[i])
		if (hex_ascii_byte < 0x30) or (hex_ascii_byte > 0x46) or \
			((hex_ascii_byte > 0x39) and (hex_ascii_byte < 0x41)):
			hex_digit = 0
		else:
			hex_digit = string.atoi (hex_ascii[i], 16)

		if (i % 2) == 0:
			bin_byte = (hex_digit << 4)
		else:
			bin_byte = (bin_byte & 0xF0) | hex_digit
			bin = bin + chr (bin_byte)

	return bin

#------------------------------------------------------------------------------

def AsciiToEbcdic (ascii):
	ebcdic = ""
	for ascii_byte in ascii:
		ebcdic = ebcdic + chr (ascii_to_ebcdic[ord (ascii_byte)])
	return ebcdic

#------------------------------------------------------------------------------

def EbcdicToAscii (ebcdic):
	ascii = ""
	for ebcdic_byte in ebcdic:
		ascii = ascii + chr (ebcdic_to_ascii[ord (ebcdic_byte)])
	return ascii

#------------------------------------------------------------------------------

def PackField (field, format, header):
	# length indicator
	if string.find (format[3], "LVAR") >= 0:
		if format[3] == "LVAR":
			nc_length = 1
		elif format[3] == "LLVAR":
			nc_length = 2
		elif format[3] == "LLLVAR":
			nc_length = 3
		elif format[3] == "LLLLVAR":
			nc_length = 4
		elif format[3] == "LLLLLVAR":
			nc_length = 5
		elif format[3] == "LLLLLLVAR":
			nc_length = 6

		len_field = len (field)
		if (len (format) > 6) and (format[6] == "BYTES"):	# length is length after packing
			if format[5] == "BCD" or format[5] == "BCD-F":
				len_field = (len (field) + 1)/2
			elif format[5] == "HEX" or format[5] == "HEX_EBCDIC":
				len_field = (len (field))*2

		if format[4] == "BINARY":
			if header:	# for header, length indicator value includes itself
				packed = chr (len_field + 1)
			else:
				packed = chr (len_field)
		elif format[4] == "BINARY2":
			if header:	# for header, length indicator value includes itself
				packed = chr (len_field + 1)
			else:
				if nc_length >= 3:
					packed = chr (len_field / 256) + chr (len_field % 256)
				else:
					packed = chr (len_field)
		else:
			if header:	# for header, length indicator value includes itself
				if format[4] == "BCD"or format[4] == "BCD-F":
					nb_length = (nc_length + 1)/2
				else:		# EBCDIC or ASCII
					nb_length = nc_length
				length = string.zfill (str (len_field + nb_length), nc_length)
			else:
				length = string.zfill (str (len_field), nc_length)
			if format[4] == "BCD":
				packed = AsciiToBcd (length)
			elif format[4] == "BCD-F":
				packed = AsciiToBcdF (length)
			elif format[4] == "EBCDIC":
				packed = AsciiToEbcdic (length)
			else:		# ASCII
				packed = length
	else:
		packed = ""

	# field value
	if format[5] == "BCD":
		value = AsciiToBcd (field)
	elif format[5] == "BCD-F":
		value = AsciiToBcdF (field)
	elif format[5] == "EBCDIC":
		value = AsciiToEbcdic (field)
	elif format[5] == "HEX":
		value = BinToHexAscii (field)
	elif format[5] == "HEX_EBCDIC":
		value = AsciiToEbcdic (BinToHexAscii (field))
	else:		# ASCII
		value = field
	packed = packed + value

	# field separator
	if format[3][:3] == "FS:":
		packed = packed + HexAsciiToBin (format[3][3:])

	return packed

#------------------------------------------------------------------------------

def UnpackField (msg, format, header):
	# length indicator

	if string.find (format[3], "LVAR") >= 0:
		if format[4] == "BINARY":
			nb_length = 1
			length = ord (msg[:nb_length])
		elif format[4] == "BINARY2":
			if string.find (format[3], "LLLVAR") < 0:
				nb_length = 1
				length = ord (msg[:nb_length])
			else:
				nb_length = 2
				length = ord (msg[0])*256 + ord (msg[1])
		elif format[4] == "BCD":
			if format[3] == "LLVAR":
				nb_length = 1
			elif format[3] == "LLLVAR":
				nb_length = 2
			length = string.atoi (BcdToAscii (msg[:nb_length]))
		elif format[4] == "BCD-F":
			if format[3] == "LLVAR":
				nb_length = 1
			elif format[3] == "LLLVAR":
				nb_length = 2
			length = string.atoi (BcdFToAscii (msg[:nb_length]))
		elif format[4] == "EBCDIC":
			if format[3] == "LVAR":
				nb_length = 1
			elif format[3] == "LLVAR":
				nb_length = 2
			elif format[3] == "LLLVAR":
				nb_length = 3
			length = string.atoi (EbcdicToAscii (msg[:nb_length]))
		else:		# ASCII
			if format[3] == "LVAR":
				nb_length = 1
			elif format[3] == "LLVAR":
				nb_length = 2
			elif format[3] == "LLLVAR":
				nb_length = 3
			elif format[3] == "LLLLVAR":
				nb_length = 4
			elif format[3] == "LLLLLVAR":
				nb_length = 5
			elif format[3] == "LLLLLLVAR":
				nb_length = 6

			length = string.atoi (msg[:nb_length])

		if header:
			length = length - nb_length	# for header, length indicator value includes itself
		msg = msg[nb_length:]
	elif format[3][:3] == "FS:":	# field separator
		fs = HexAsciiToBin (format[3][3:])
		length = string.find (msg, fs)
	else:
		length = format[2]	# fixed length

	# field value
	len_field = length
	if ((len (format) <= 6) or (format[6] <> "BYTES")) and (format[3][:3] <> "FS:"):	# length is length before packing
		if format[5] == "BCD" or format[5] == "BCD-F":
			len_field = (length + 1)/2
		elif format[5] == "HEX" or format[5] == "HEX_EBCDIC":
			len_field = length*2

	if format[5] == "BCD":
		field = BcdToAscii (msg[:len_field])
		if ((len (format) <= 6) or (format[6] <> "BYTES")) and len (field) > length:	# length is odd number
			field = field[1:]
	elif format[5] == "BCD-F":
		field = BcdFToAscii (msg[:len_field])
		if ((len (format) <= 6) or (format[6] <> "BYTES")) and len (field) > length:	# length is odd number
			field = field[1:]
	elif format[5] == "EBCDIC":
		field = EbcdicToAscii (msg[:len_field])
	elif format[5] == "HEX":
		field = HexAsciiToBin (msg[:len_field])
	elif format[5] == "HEX_EBCDIC":
		field = HexAsciiToBin (EbcdicToAscii (msg[:len_field]))
	else:		# ASCII
		field = msg[:len_field]
	msg = msg[len_field:]

	if format[3][:3] == "FS:":	# field separator
		msg = msg[len (fs):]

	return (field, msg)

#==============================================================================

def Equal (value, value_expected):
	if len (value) <> len (value_expected):
		return 0
	
	# lists need to be treated differently
	if type(value) is types.ListType:
		for i in range(0, len(value)):
			if not Equal(value[i], value_expected[i]):
				return 0
		return 1

	# where expected value contains "?" do not compare, but treat as equal
	b = 0
	i = string.find (value_expected, "?")
	while i >= 0:
		i = i + b
		b = i + 1
		value_expected = value_expected[:i] + value[i] + value_expected[i+1:]
		i = string.find (value_expected[b:], "?")

	return (value == value_expected)

#==============================================================================

def GenRandomString( prepend_string, total_length, append_string):
	# generate a random string of the form <prepend>+<random#>+<append> with a total length of total_length
	# if len(prepend)+len(append) >= total_length then the string returned is <prepend>+<append> truncated to the appropriate length
	# prepend and append may be empty strings, in which case a random number string of the given length is returned
	prepend_len	= len(prepend_string)
	append_len	= len(append_string)
	rand_len		= total_length - (prepend_len + append_len)

	if rand_len <= 0:
		# deal with the overflow condition and exit	
		temp_str = prepend_string + append_string
		return temp_str[:total_length]
	else:
		#deal with the proper conditions...
		# produce string of zeroes of required length
		# (n.b. the required length might be shorter than the random number generated)
		rand_str = string.zfill("0",rand_len) + str(whrandom.randint(0,999999999))
		rand_str	= prepend_string + rand_str[-rand_len:] + append_string
		return rand_str

#------------------------------------------------------------------------------

def GenValidRandomPan( bin_nbr, total_length ):
	# generate a random PAN with the given BIN and PAN length, incl a valid Luhn check digit
	pan_without_luhn = GenRandomString( bin_nbr, total_length-1, "")
	temp = 0

	for i in range( (total_length-2), -1, -2):
		temp = temp + LUHN_SEQ[string.atoi(pan_without_luhn[i])]
	for i in range( (total_length-3), -1, -2):
		temp = temp + string.atoi(pan_without_luhn[i])

	luhn_digit = (10 - (temp % 10)) % 10

	return (pan_without_luhn + str(luhn_digit))

#------------------------------------------------------------------------------

def GenTrack2( start_sentinel, bin_nbr, total_length_pan, the_rest ):
	# gen a track 2: random PAN with valid Luhn check digit and optional start sentinel
	# and the rest is everything from the separator onwards, incl separators...
	# NB: if you want a deliberately bad luhn digit,
	# put the first digit of the BIN in the start sentinel field,
	# remove it from the bin_nbr field and reduce the total_length_pan by one

	return (start_sentinel + GenValidRandomPan(bin_nbr,total_length_pan) + the_rest)

#------------------------------------------------------------------------------

def getWDDXDataTag(data, tag, offset):
	start_index = string.find(data, tag, offset) + len(tag) + 2
	end_index = string.find(data[start_index : ], "\'")
	return data[start_index : start_index + end_index]

#------------------------------------------------------------------------------

def getWDDXHeaderTag(header, tag):
	start_index = string.find(header, tag) + len(tag) + 2
	end_index = string.find(header[start_index : ], "\'")
	return header[start_index : start_index + end_index]

#------------------------------------------------------------------------------

def getWDDXClassNameTag(header):
	start_packet_index = regex.search("[a-zA-Z]+", header)
	end_packet_index = regex.search("[0-9]+", header[start_packet_index : ])
	return header[start_packet_index : start_packet_index + end_packet_index]

#------------------------------------------------------------------------------

def getWDDXArrayLengthTag(data):
	tag = "<array length="
	start_index = string.find(data, tag)
	end_index = string.find(data, "\'", start_index+len(tag)+1)
	return data[start_index+len(tag)+1 : end_index]

#------------------------------------------------------------------------------

def stripWDDXArrayLengthTag(data):
	tag = "<array length="
	start_index = string.find(data, tag)
	end_index = string.find(data, ">", start_index)
	data = data[0 : start_index] + data[end_index+1 : ]
	tag = "</array>"
	start_index = string.find(data, tag)
	return data[0 : start_index] + data[start_index+len(tag) : ]

#------------------------------------------------------------------------------

def stripWDDXHeader(data):
	index = string.find(data, "<data>")
	header = data[0 : index]
	data = data[index : ]
	return [header, data]

#------------------------------------------------------------------------------

def stripWDDXTrailer(data):
	return data[0 : string.find(data, "</wddxPacket>")]

#------------------------------------------------------------------------------

def startsWithTag(test_string, starter):
	full_starter_tag = "<"+starter
	if test_string[0 : len(full_starter_tag)] == full_starter_tag:
		return starter
	else:
		return ""

#------------------------------------------------------------------------------

def findIndexOfMatchingTag(test_string, open_tag, close_tag, start_index):
	offset = start_index
	match_count = 0
	while offset < len(test_string):
		next_open_find = string.find(test_string, open_tag, offset)
		if next_open_find == -1:
			next_open_find = len(test_string)
		next_close_find = string.find(test_string, close_tag, offset)
		if next_close_find == -1:
			next_close_find = len(test_string)
		if next_open_find < next_close_find:
			offset = next_open_find + len(open_tag)
			match_count = match_count + 1
		else:
			offset = next_close_find + len(close_tag)
			match_count = match_count - 1
		if match_count == 0:
			return next_close_find

#==============================================================================

class DBConnection:
	def __init__ (this):
		this.db_con = odbc.odbc ("realtime/sa/m0sa1c$$")	# open a database connection (datasource/user/password)

#------------------------------------------------------------------------------

	def DoSQL (this, query, params):
		cursor = this.db_con.cursor()
		
		if params == None:
			cursor.execute (query)
		else:
			cursor.execute (query % params)
		result = cursor.fetchall()
		cursor.close()
		return result

#------------------------------------------------------------------------------

	def DoSQL2 (this, query):
		cursor = this.db_con.cursor()
		cursor.execute (query)
		cursor.close()

#==============================================================================

class TestCase:
	def __init__ (this, case):
		this.profile = case[0]
		this.source_node = case[1]
		this.sink_node = case[2]
		this.name = case[4]
		this.overrider = case[5]
		this.next_interaction = 0
		this.msgs = {}	# key = left/right + msg_type, value = fields
		this.nr_times_run = 0
		this.total_time_run = 0

#==============================================================================

class ICCProcessor:
	def recursivelyPackXMLData(this, tuple_list):
		# XML data is now supported in a List structure.
		# Previously it was supported as a Dictionary. 
		# Validate that the data is in the correct new format.
		if type(tuple_list) is types.DictType:
			print ("ERROR: The following XML is not formatted correctly. (DictType received, ListType expected. XML will need to be updated to use a list because the ordering must conform to IccData.xsd)")
			print tuple_list
			sys.exit(1)

		if type(tuple_list) is types.ListType:
			this_level_data = ""
			offset = 0
			while offset < len(tuple_list):
				if type(tuple_list[offset]) is types.ListType:
					# Entry is a List
					value = tuple_list[offset]
					this_level_data = this_level_data+str(this.recursivelyPackXMLData(value))
					offset = offset + 1
				elif not type(tuple_list[offset]) is types.DictType:
					# Found a tag
					tag = str(tuple_list[offset])
					value = tuple_list[offset+1]
					
					this_level_data = this_level_data+"<"+str(tag)+">"
					if type(value) is types.ListType:
						this_level_data = this_level_data+str(this.recursivelyPackXMLData(value))
					else:
						this_level_data = this_level_data+str(value)
					this_level_data = this_level_data+"</"+str(tag)+">"
	
					offset = offset + 2
				else:
					# Entry is a dictionary, which is not valid.
					this.recursivelyPackXMLData(tuple_list[offset])
					offset = offset + 1
	
			return this_level_data

#------------------------------------------------------------------------------

	def packXMLData(this, xml_dict):
		version = str(xml_dict["version"])
		encoding = str(xml_dict["encoding"])
		data = this.recursivelyPackXMLData(xml_dict["IccData"])
		data = "<?xml version=\""+version+"\" encoding=\""+encoding+"\"?> <IccData>"+data+"</IccData>"
		len_data = str(len(data))
		data = "17IccData"+str(len(len_data))+len_data+data
		return data

#------------------------------------------------------------------------------
	
	def recursivelyPackWDDXData(this, dict):
		if type(key_value) is types.DictType:
			this_level_data = "<struct>"
			for key in key_value.keys():
				this_level_data = this_level_data + "<var name='"+str(key)+"'>"+this.recursivelyPackWDDXData(key_value[key])+"</var>"
			this_level_data = this_level_data+"</struct>"
			return this_level_data
		else:
			return "<string>"+key_value+"</string>"

#------------------------------------------------------------------------------

	def packWDDXData(this, wddx_dict):
		version = str(wddx_dict["version"])
		array_length = str(wddx_dict["array_length"])
		class_name = str(wddx_dict["class_name"])
		data = str(this.recursivelyPackWDDXData(wddx_dict["data"]))
		data_header = "<wddxPacket version=\'"+version+"\'><header/><data><array length=\'"+array_length+"\'>"
		data_trailer = "</array></data></wddxPacket>"
		data = data_header+data+data_trailer
		len_data = str(len(data))
		len_class_name = str(len(class_name))
		header = str(len(len_class_name))+len_class_name+class_name+str(len(len_data))+len_data
		return header+data

#------------------------------------------------------------------------------	

	def preprocessICCData(this, fields):
		if type(fields) is types.DictType:
			if fields.has_key(127):
				if type(fields[127]) is types.DictType:
					if fields[127].has_key(25):
						if type(fields[127][25]) is types.DictType:
							save_dict = fields[127][25]
							xml_data = ""
							wddx_data = ""
							if fields[127][25].has_key("xml"):
								xml_data = this.packXMLData(fields[127][25]["xml"])
							if fields[127][25].has_key("wddx"):
								wddx_data = this.packWDDXData(fields[127][25]["wddx"])
							fields[127][25] = xml_data+wddx_data
							return save_dict

#------------------------------------------------------------------------------	

	def getICCDataAsSingleFieldFromDict(this, icc_dict):
		xml_data = ""
		wddx_data = ""
		if icc_dict.has_key("xml"):
			xml_data = this.packXMLData(icc_dict["xml"])
		if icc_dict.has_key("wddx"):
			wddx_data = this.packWDDXData(icc_dict["wddx"])
		return xml_data+wddx_data

#------------------------------------------------------------------------------	

	def getICCDataAsSingleField(this, fields):
		xml_data = ""
		wddx_data = ""
		if fields[127][25].has_key("xml"):
			xml_data = this.packXMLData(fields[127][25]["xml"])
			del fields[127][25]["xml"]
		if fields[127][25].has_key("wddx"):
			wddx_data = this.packWDDXData(fields[127][25]["wddx"])
			del fields[127][25]["wddx"]
		return xml_data+wddx_data

#------------------------------------------------------------------------------	
	
	def buildICCListFromXML(this, data):
		len_open_tag_controls = 2
		len_close_tag_controls = 3
		if data[0:1] == "<":
			this_level_list = []
			offset = 0
			len_data = len(data)
			while offset < len_data:
				tag = data[offset+1 : string.find(data, ">", offset)]
				len_tag = len(tag)
				start_of_sub_data = offset+len_tag+len_open_tag_controls
				sub_data = data[start_of_sub_data : string.find(data, "</"+tag+">", start_of_sub_data)]
				passed_up = this.buildICCListFromXML(sub_data)
				this_level_list.append([tag, passed_up])
				offset = offset + (2 * (len(tag))) + len_open_tag_controls + len(sub_data) + len_close_tag_controls
				
			return this_level_list
		else:
			return data

#------------------------------------------------------------------------------

	def getXMLHeaderTag(this, header, tag):
		start_index = string.find(header, tag) + len(tag) + 2
		end_index = string.find(header[start_index : ], "\"")
		return header[start_index : start_index + end_index]

#------------------------------------------------------------------------------

	def stripXMLHeader(this, data):
		index = string.find(data, "<IccData>")
		header = data[0 : index]
		data = data[index : ]
		return [header, data]

#------------------------------------------------------------------------------				

	def parseXMLData(this, data):
		header_and_remainder = this.stripXMLHeader(data)
		header = header_and_remainder[0]
		version = this.getXMLHeaderTag(header, "version")
		encoding = this.getXMLHeaderTag(header, "encoding")
		data = header_and_remainder[1]
		dict = {"version" : version, "encoding" : encoding}
		data_list = this.buildICCListFromXML(data)
		# pull out the IccData element and hash on it (and other top level elements)
		offset = 0
		while offset < len(data_list):
			top_level_tupl = data_list[offset]
			key = str(top_level_tupl[0])
			val = top_level_tupl[1]
			dict[key] = val
			offset = offset + 1
		return dict

#------------------------------------------------------------------------------

	def unpackXMLICCData(this, data):
		xml_start_index = string.find(data, "17IccData")
		xml_dict = {}
		if xml_start_index != -1:
			xml_end_index = string.find(data, "</IccData>")
			xml_data = data[xml_start_index : xml_end_index+len("</IccData>")]
			xml_dict = this.parseXMLData(xml_data)
		return xml_dict
	
#------------------------------------------------------------------------------

	def buildICCDictFromWDDX(this, data):
		len_open_tag_controls = 2
		len_close_tag_controls = 3
		starts_with = ""
		starts_with = startsWithTag(data, "struct")
		if starts_with == "":
			starts_with = startsWithTag(data, "data")
		if starts_with == "":
			starts_with = startsWithTag(data, "var")

		if starts_with == "data" or starts_with == "struct" or starts_with == "var":
			this_level_dict = {}
			offset = 0
			len_data = len(data)
			while offset < len_data:
				if starts_with == "struct" or starts_with == "data":
					start_of_sub_data = offset+len(starts_with)+len_open_tag_controls
					matching_tag_index = findIndexOfMatchingTag(data, "<"+starts_with+">", "</"+starts_with+">", offset)
					sub_data = data[start_of_sub_data : matching_tag_index]
					passed_up = this.buildICCDictFromWDDX(sub_data)
					offset = offset + (2 * (len(starts_with))) + len_open_tag_controls + len(sub_data) + len_close_tag_controls
					if starts_with == "struct":
						# don't add struct as a key
						this_level_dict.update(passed_up)
					else:
						# this is data, add it as a key
						this_level_dict[starts_with] = passed_up
				else:
					# this is a var
					#<data><struct><var name='CryptogramTransactionType'><string>23</string></var><var name='TerminalTransactionDate'><string>010203</string></var><var name='CryptogramInformationData'><string>99</string></var><var name='IssuerApplicationData'><struct><var name='SchemeDiscretionaryDataRfu'><string>0A0B0C0D0E</string></var></struct></var><var name='CryptogramCashbackAmount'><string>050403020100</string></var><var name='ApplicationTransactionCounter'><string>0909</string></var><var name='UnpredictableNumber'><string>06060606</string></var><var name='TerminalVerificationResult'><string>3132333435</string></var><var name='CryptogramCurrencyCode'><string>844</string></var><var name='ApplicationInterchangeProfile'><string>0505</string></var><var name='AuthorisationRequestCryptogram'><string>ABCDEFFEDCBAAABB</string></var><var name='CryptogramAmount'><string>070707080808</string></var><var name='ApplicationIdentifier'><string>00000000000000000000000000000000</string></var></struct></array></data>
					key = getWDDXDataTag(data, "name", offset)
					full_tag = "<var name=\'"+key+"\'>"
					start_of_sub_data = offset+len(full_tag)
					matching_tag_index = findIndexOfMatchingTag(data, "<var ", "</var>", offset)
					sub_data = data[start_of_sub_data : matching_tag_index]
					passed_up = this.buildICCDictFromWDDX(sub_data)
					offset = offset + len(full_tag) + len(sub_data) + 6#"</var>"
					this_level_dict[key] = passed_up
			return this_level_dict
		else:
			#<string>value</string>
			#0123456789
			to_return = data[8 : string.find(data, "</string>")]
			return to_return

	#------------------------------------------------------------------------------

	def parseWDDXData(this, data):
		header_and_remainder = stripWDDXHeader(data)
		header = header_and_remainder[0]
		data = header_and_remainder[1]
		version = getWDDXHeaderTag(header, "version")
		class_name = getWDDXClassNameTag(header)
		array_length = getWDDXArrayLengthTag(data)
		dict = {"version" : version, "class_name" : class_name, "array_length" : array_length}
		data = stripWDDXArrayLengthTag(data)
		data = stripWDDXTrailer(data)
		data_dict = this.buildICCDictFromWDDX(data)
		dict.update(data_dict)
		return dict
		
#------------------------------------------------------------------------------	

	def unpackWDDXICCData(this, data):
		wddx_dict = {}
		wddx_end_index = string.find(data, "</wddxPacket>")
		if wddx_end_index != -1:
			wddx_data = data
			wddx_start_index = 0
			xml_end_index = string.find(data, "</IccData>")
			if xml_end_index != -1:
				if wddx_end_index < xml_end_index:
					#wddx is at the beginning of the message followed by xml
					wddx_data = data[0 : wddx_end_index+len("</wddxPacket>")]
				else:
					#wddx is at the end of the message preceded by xml
					wddx_search_from_index = xml_end_index + len("</IccData>")
					wddx_data = data[wddx_search_from_index : wddx_end_index+len("</wddxPacket>")]
					wddx_start_index = wddx_search_from_index
			wddx_dict = this.parseWDDXData(wddx_data)
		return wddx_dict

#------------------------------------------------------------------------------	

	def unpackICCData(this, icc_data):
		xml_icc_dict = this.unpackXMLICCData(icc_data)
		wddx_icc_dict = this.unpackWDDXICCData(icc_data)
		icc_dict = {}
		if xml_icc_dict != {}:
			icc_dict["xml"] = xml_icc_dict
		if wddx_icc_dict != {}:
			icc_dict["wddx"] = wddx_icc_dict
		return icc_dict

#------------------------------------------------------------------------------	

	def postprocessICCData(this, fields):
		if type(fields) is types.DictType:
			if fields.has_key(127):
				if type(fields[127]) is types.DictType:
					if fields[127].has_key(25):
						icc_field_dict = this.unpackICCData(fields[127][25])
						del fields[127][25]
						fields[127][25] = icc_field_dict
				

#==============================================================================		

class TestEngine:
	def __init__ (this, node_test_list = [],	# list of interchanges that will be running and tested
		           max_errors = 2,					# stop after so many errors
		           node_ignore_list = [],		# list of interchanges that must be ignored
		           connect_on_demand = 0):		# 0 = connections established now, 1 = connections established as needed
		print ""
		print "-------------------------------------------------------------------------------"
		print "Testing started on", time.ctime (time.time()), "by", os.environ["USERNAME"], "at", os.environ["COMPUTERNAME"]
		print "-------------------------------------------------------------------------------"
		this.iccprocessor = ICCProcessor()
		this.db = DBConnection()

		this.nodes = {}

		for node in node_test_list:

			# get source and sink node for this interchange
			q = "SELECT source_node, sink_node FROM node WHERE node='%s'"
			try:
				row = this.db.DoSQL (q, node)[0]
			except IndexError:
				continue
			source = row[0]
			sink = row[1]

			# get outside connection details if this node will be running
			q = "SELECT sap, sap_type, protocol, address FROM node_saps WHERE node='%s'"
			row = this.db.DoSQL (q, node)[0]
			sap_name = row[0]
			sap_type = row[1]			# 0 = client, 1 = server
			sap_protocol = row[2]	# 0 = TCP/IP, 11 = TCP/IP (INETCO)
			port_nr = row[3]
			if sap_protocol == 11:	# TCP/IP (INETCO)
				sap_protocol = 1
			if sap_protocol <> 0 and sap_protocol <> 1:
				continue

			if sap_type == 0:	# client
				q = "SELECT address FROM node_conns WHERE sap='%s'"
				address = this.db.DoSQL (q, (sap_name))[0][0]
				host = ""
				port_nr = string.atoi (string.splitfields (address, ",")[-1])

				if connect_on_demand == 0:
					# wait for connection from interchange
					s = socket.socket (socket.AF_INET, socket.SOCK_STREAM)
					s.bind (("", port_nr))
					print "Waiting for connection from %s on %d" % (node, port_nr)
					s.listen (1)
					connection, address = s.accept()
					print "Connected from", address

			else:	# server
				q = "SELECT host FROM tasks WHERE task_name='Transaction Manager'"
				host = this.db.DoSQL (q, None)[0][0]
				port_nr = string.atoi (string.splitfields (port_nr, ",")[-1])

				if connect_on_demand == 0:
					# connect to interchange
					s = socket.socket (socket.AF_INET, socket.SOCK_STREAM)
					print "Connecting to %s on %s port %d" % (node, host, port_nr)
					try:
						s.connect ((host, port_nr))
					except:
						try:
							this.PrintError("Could not connect..trying again in 10 secs")
							time.sleep(10)
							s.connect ((host, port_nr))
						except:
							print "Could not connect"
							s.close()
							sys.exit (1)
					print "Connected"
					connection = s

			if connect_on_demand == 0:
				connection.setblocking (0)		# set to non-blocking mode
			else:
				connection = None
			this.nodes[source] = [connection, host, port_nr, sap_name, sap_type, sap_protocol, sink]
			this.nodes[sink] = [connection, host, port_nr, sap_name, sap_type, sap_protocol, source]

		# get list of source/sink nodes that TM will connect to
		q = "SELECT node, port_nr FROM tm_nodes"
		node_list = this.db.DoSQL (q, None)
		for row in node_list:
			node = row[0]
			if (row[1] == None) or (node in this.nodes.keys()):
				continue

			# ignore if a source/sink node for an interchange that should be ignored
			q = "SELECT node FROM node WHERE source_node='%s' OR sink_node='%s'"
			rows = this.db.DoSQL (q, (node, node))
			if (len (rows) > 0) and (rows[0][0] <> None) and (rows[0][0] in node_ignore_list):
				continue

			# ignore if a tm source/sink node that should be ignored
			if (node in node_ignore_list):
				continue
				
			sap_name = ""
			sap_type = 0		# client
			sap_protocol = 0	# TCP/IP
			port_nr = string.atoi (row[1])

			if connect_on_demand == 0:
				# wait for connection from TM
				s = socket.socket (socket.AF_INET, socket.SOCK_STREAM)
				s.bind (("", port_nr))
				print "Waiting for connection to %s (%d)" % (node, port_nr)
				s.listen (1)
				connection, address = s.accept()
				print "Connected from", address
				connection.setblocking (0)		# set to non-blocking mode
			else:
				connection = None

			this.nodes[node] = [connection, "", port_nr, sap_name, sap_type, sap_protocol, None]

		# determine highest sys trace audit number in tm_trans
		q = "SELECT CONVERT (INT, MAX (srcnode_sys_trace)) FROM tm_trans"
		this.sys_trace = this.db.DoSQL (q, None)[0][0]
		if this.sys_trace == None:
			this.sys_trace = 0

		# determine highest switch key in tm_trans
		q = "SELECT CONVERT (INT, srcnode_key) FROM tm_trans WHERE tran_nr = (SELECT MAX (tran_nr) FROM tm_trans WHERE DATALENGTH (srcnode_key) < 5)"
		result = this.db.DoSQL (q, None)
		if len (result) > 0:
			this.switch_key = result[0][0]
			if this.switch_key == None:
				this.switch_key = 0
		else:
			this.switch_key = 0

		this.max_errors = max_errors
		this.error_count = 0
		this.debug = 0
		this.test_case_filter = None
		this.monitor_eventlog = 0

		# the messages dictionary is not cleared at the beginning of every test
		# case, so that reversals can reference fields in the previous transaction
		this.msgs = {}	# key = left/right + msg_type, value = fields

#------------------------------------------------------------------------------
	def printMsgs(this):
		print "########################################################"
		print this.msgs
		print "########################################################"

#------------------------------------------------------------------------------

	def DebugOn (this):
		this.debug = 1

#------------------------------------------------------------------------------

	def SetSeqNbr (this, tag_name, number):
		# set the sequence number, a counter independent of the SYS_TRACE
		# for any script that might need it, e.g. for uniqueness of txns etc.
		seq_counters[tag_name] = number - 1

#------------------------------------------------------------------------------

	def SetTestCaseFilter (this, nf):
		this.test_case_filter = nf

#------------------------------------------------------------------------------
		
	def PrintError (this, *objs_to_print):
		sys.stdout.write ("ERROR: ")
		for p in objs_to_print:
			sys.stdout.write (str (p))
			sys.stdout.write (" ")
		sys.stdout.write ("\n")

		this.test_case_error = 1

#------------------------------------------------------------------------------

	def copyListOfLists(this, old_list):
	    if type(old_list) is types.ListType:
	        new_list = []
	        for i in old_list:
	            if type(i) is types.ListType:
	                i = this.copyListOfLists(i)
	            new_list.append(i)
	    return new_list
    
#------------------------------------------------------------------------------

	def recursivelyCopyDictionary(this, new_dict, old_dict):
		for key in old_dict.keys():
			if type(old_dict[key]) is types.DictType:
				new_dict[key] = this.recursivelyCopyDictionary({}, old_dict[key])
			elif type(old_dict[key]) is types.ListType:
				new_dict[key] = this.copyListOfLists(old_dict[key])
			else:
				new_dict[key] = old_dict[key]
		return new_dict

#------------------------------------------------------------------------------

	def recursivelyReplaceList(this, i, selector, elem_list, replace_with):
		tag_to_match = selector[i]
		if i < (len(selector)-1):
			# Still indexing into the list. Not at leaf level yet.
			for elem in elem_list:
				# The list of icc data is composed of tuples
				if tag_to_match == elem[0]:
					this.recursivelyReplaceList(i+1, selector, elem[1], replace_with)
					break
		else:
			# At the leaf depth
			for i in range(0,len(elem_list)):
				elem = elem_list[i]
				if tag_to_match == elem[0]:
					if len(replace_with) > 0 and replace_with <> "NOT_PRESENT":
						elem[1] = replace_with
					else:
						del elem_list[i]
					break

#------------------------------------------------------------------------------

	def recursivelyReplace(this, i, selector, elem, replace_with):
		if type(elem) is types.ListType:
			if len(selector) > 5 and \
				selector[2] == "127" and selector[3] == "25" and \
				selector[4] == "xml" and selector[5] == "IccData":
				# Special case: The contents is a list, not a dictionary.
				this.recursivelyReplaceList(5+1, selector, elem, replace_with)
				return

		if i < (len(selector)-1):
			if regex.search("[0-9]+", selector[i]) == 0:
				this.recursivelyReplace(i+1, selector, elem[string.atoi(selector[i])], replace_with)
			else:
				this.recursivelyReplace(i+1, selector, elem[selector[i]], replace_with)
		else:
			if len(replace_with) > 0:
				if regex.search("[0-9]+", selector[-1]) == 0:
					elem[string.atoi(selector[-1])] = replace_with
				else:
					elem[selector[-1]] = replace_with
			else:
				if regex.search("[0-9]+", selector[-1]) == 0:
					del elem[string.atoi(selector[-1])]
				else:
					del elem[selector[-1]]

#------------------------------------------------------------------------------
	
	def OverrideProfile (this, profile, overrider):
		# copy profile, else original is changed
		new_profile = []

		for i in range (len (profile)):
			message_flow = profile[i][0]
			message_template = ""
			if len(profile[i]) == 3:
				message_template = profile[i][1]
				message_content = this.recursivelyCopyDictionary({}, profile[i][2]) # recursively copy the old dictionary
			else:
				message_content = this.recursivelyCopyDictionary({}, profile[i][1]) # recursively copy the old dictionary
			if message_template != "":
				new_profile.append((message_flow, message_template, message_content))
			else:
				new_profile.append((message_flow, message_content))


		if overrider == None:
			return new_profile

		for replacement in overrider:
			dest = string.splitfields (replacement[0], ".")
			if len (dest) < 2:
				this.PrintError ("Invalid replacement:", replacement[0])
				continue

			for i in range (0, len (new_profile)):
				if (string.find (new_profile[i][0], dest[0]) >= 0) and \
					(len (new_profile[i][-1]) > 0) and (new_profile[i][-1][0] == dest[1]):
					if len (dest) == 2:
						if replacement[1] == "TIMEOUT":
							# delete field dictionary
							for k in new_profile[i][-1].keys():
								del new_profile[i][-1][k]
						elif replacement[1][:6] == "DELAY_":
							y = new_profile[i][-1]
							x = new_profile[i][:-1]
							new_profile[i] = x + (replacement[1], y)	# insert as 2nd last item of tuple
						else:
							this.PrintError ("Invalid replacement:", replacement[1])
						break
						
					field = string.atoi (dest[2])
					if len (dest) < 4:
						if len (replacement[1]) > 0:
							new_profile[i][-1][field] = replacement[1]
						else:
							del new_profile[i][-1][field]
					else:
						if not isinstance (new_profile[i][-1][field], types.DictType):
							this.PrintError ("Invalid replacement:", replacement[0])
							break
						this.recursivelyReplace(3, dest, new_profile[i][-1][field], replacement[1])
					break

		return new_profile

#------------------------------------------------------------------------------

	def AddFields (this, fields, fields_template):
		if fields_template["FORMAT"] == "STREAM":
			# copy message type field
			f = fields_template["0"][0]
			if (len (f) > 2) and (f[:2] == "C:"):
				fields[0] = fields[string.atoi (f[2:])]	# "C:1" indicates copy field 1
			elif not fields.has_key (0):
				fields[0] = "????"

			# add constant fields from template
			for i in fields_template.keys():
				f = fields_template[i][0]
				if (len (f) > 6) and (f[:6] == "CONST:"):
					fields[string.atoi (i)] = HexAsciiToBin (f[6:])

#------------------------------------------------------------------------------

	def MapField (this, field, field_format):
		# mapping not supported for struct/binary data
		if (field_format == "struct") or (field_format == "b"):
			return field

		v = string.splitfields (field, "|")
		for i in range (len (v)):

			if v[i] == "SYS_TRACE":
				if this.sys_trace <> 999999:
					this.sys_trace = this.sys_trace + 1
					v[i] = string.zfill (str (this.sys_trace), 6)
				else:
					this.sys_trace = 0
					v[i] = string.zfill (str (this.sys_trace), 6)	
			elif v[i] == "SWITCH_KEY":
				this.switch_key = this.switch_key + 1
				v[i] = str (this.switch_key)
			elif v[i] == "AUTH_CODE":	# hhmmss
				v[i] = time.strftime ("%H%M%S", time.localtime (time.time()))
			elif v[i] == "UTC":	# GMT in MMDDhhmmss format
				v[i] = time.strftime ("%m%d%H%M%S", time.gmtime (time.time()))
			elif v[i] == "TIME":	# random time in hhmmss format
				v[i] = string.zfill (str (whrandom.randint (0, 23)), 2)
				v[i] = v[i] + string.zfill (str (whrandom.randint (0, 59)), 2)
				v[i] = v[i] + string.zfill (str (whrandom.randint (0, 59)), 2)
			elif v[i] == "TODAY":	# MMDD
				v[i] = time.strftime("%m%d", time.localtime (time.time()))
			elif v[i] == "YESTERDAY":	# MMDD (today - 1)
				v[i] = time.strftime("%m%d", time.localtime(time.time()-86400))
			elif v[i] == "TOMORROW":	# MMDD (today + 1)
				v[i] = time.strftime("%m%d", time.localtime(time.time()+86400))

			else:
				# check for complex mappings of the form "<directive>:<param1>:<param2>:...:<paramN>"
				vv = string.splitfields( v[i], ":" )
				vv_len = len(vv)
				
				if vv_len > 2:		#  don't go in here unnecessarily
			
					if (vv[0]=="SEQ_NBR") and (vv_len == 3): # "SEQ_NBR:<name>:<len>"
						# an independent sequence number, not linked to the STAN; identified by the tag name
						if seq_counters[vv[1]] <> 999999:
							seq_counters[vv[1]] = seq_counters[vv[1]] + 1
						else:
							seq_counters[vv[1]] = 0
						s_n_len = string.atoi(vv[2])
						v[i] = string.zfill( str(seq_counters[vv[1]]), s_n_len)[-s_n_len:]
					elif (vv[0]=="LUHN") and (vv_len == 3):		# "LUHN:<bin>:<pan_len>" to generate random PAN with Luhn
						v[i] = GenValidRandomPan( vv[1], string.atoi(vv[2]) )
					elif (vv[0]=="TRACK2") and (vv_len == 5):		# "TRACK2:<ss>:<bin>:<total_len>:<the_rest>"
						v[i] = GenTrack2( vv[1], vv[2], string.atoi(vv[3]), vv[4] )
					elif (vv[0]=="RANDSTR") and (vv_len == 4):	# "RANDSTR:<pre>:<total_len>:<post>"
						v[i] = GenRandomString( vv[1], string.atoi(vv[2]), vv[3] )

		field = string.joinfields (v, "|")
		return field

#------------------------------------------------------------------------------

	def MapFields (this, fields, fields_template, field_prefix):
		for i in fields.keys():
			if isinstance (fields[i], types.DictType):
				fields[i] = this.MapFields (fields[i], fields_template, str (i) + ".")
			else:
				if fields_template.has_key(field_prefix + str (i)):
					fields[i] = this.MapField (fields[i], fields_template[field_prefix + str (i)][0])
		return fields

#------------------------------------------------------------------------------

	def getAsStringOrIntType(this, a):
		if regex.search("[0-9]", a) == 0:
			return string.atoi(a)
		else:
			if a[0] == "-":
				if regex.search("[0-9]", a[1 : ]) == 0:
					return string.atoi(a)
				else:
					return str(a)					
			else:	
				return str(a)

#------------------------------------------------------------------------------

	def recurseExtractFrom(this, path, entry):
		if type(entry) is types.DictType and path != []:
			selection_key = this.getAsStringOrIntType(path[0])
			if entry.has_key(selection_key):
				return this.recurseExtractFrom(path[1 : ], entry[selection_key])
			else:
				return ""
		else:
			return entry
		
#------------------------------------------------------------------------------

	def getSpecialStringFromPath(this, path):
		if path == "PAN" or path == "EXPIRY_DATE":
			return path
		else:
			return ""

#------------------------------------------------------------------------------

	def getSpecialAssignmentsFromPath(this, path):
		last_string = path[-1]
		if re.match("[\[]+[0-9]+[:]+[0-9]+[\]]+", last_string) != None:
			special_string = this.getSpecialStringFromPath(path[-2])
			if special_string == "":
				return [path[:-1], [special_string, last_string]]
			else:
				return [path[:-2], [special_string, last_string]]
		elif last_string == "PAN" or last_string == "EXPIRY_DATE":
			return [path[:-1], [last_string]]
		else:
			return [path, []]

#------------------------------------------------------------------------------

	def getSubFieldFromExtractedValue(this, value, tag):
		if value == "":
			return value
		tokens = re.split("[=|D]", value)
		if tag == "PAN":
			return tokens[0]
		elif tag == "EXPIRY_DATE":
			return tokens[1][:4]
		else:
			return value

#------------------------------------------------------------------------------

	def trimWithFormatter(this, value, formatter):
		if value == "":
			return value
		tokens = re.split("[\[:\]]+", formatter)
		return value[string.atoi(tokens[1]) : string.atoi(tokens[2])]

#------------------------------------------------------------------------------

	def getCopyInFrom(this, direction, copy_from, fields_template):
		path = string.split(direction, ".")
		message_id =  path[0]+path[1]
		if not copy_from.has_key(message_id):
			this.copy_error = "Could not copy from "+str(path[0])+"."+str(path[1])
			return None
		message_content_dict = copy_from[message_id]
		if len(path) < 2:
			this.copy_error = "Could not copy from "+str(path[0])
			return None
		if len(path) == 2:
			# copy whole message
			if copy_from[message_id].has_key(127):
				if copy_from[message_id][127].has_key(25):
					icc_dict_save = copy_from[message_id][127][25]
					icc_as_one = this.iccprocessor.getICCDataAsSingleField(copy_from[message_id])
					copy_from[message_id][127][25] = icc_as_one
					to_return = this.BuildMsg (copy_from[message_id], fields_template["FORMAT"], "", fields_template)
					copy_from[message_id][127][25] = icc_dict_save
					return to_return
			return this.BuildMsg (copy_from[message_id], fields_template["FORMAT"], "", fields_template)
			
		search_path = path[2 : ]
		path_and_special = this.getSpecialAssignmentsFromPath(path[2 : ])
		extracted_value = this.recurseExtractFrom(path_and_special[0], message_content_dict)
		if len(path_and_special[1]) == 2:
			extracted_value = this.getSubFieldFromExtractedValue(extracted_value, path_and_special[1][0])
			extracted_value = this.trimWithFormatter(extracted_value, path_and_special[1][1])
		elif len(path_and_special[1]) == 1:
			extracted_value = this.getSubFieldFromExtractedValue(extracted_value, path_and_special[1][0])
		return extracted_value

#------------------------------------------------------------------------------

	def getFormattingTuple(this, path, fields_template):
		while path != "":
			if fields_template.has_key(path):
				return fields_template[path]
			else:
				path = path[0 : string.rfind(path, ".")]
		return []

#------------------------------------------------------------------------------

	def getFormatOfField(this, path, fields_template):
		while path != "":
			if fields_template.has_key(path):
				return [path, fields_template[path][0]]
			else:
				path = path[0 : string.rfind(path, ".")]
		return []

#------------------------------------------------------------------------------

	def getFieldComparator(this, path, fields_template):
		while path != "":
			if fields_template.has_key(path):
				try:
					return [path, fields_template[path][6]]
				except IndexError:
					# The last element is optional, if not present
					# then we'll do straight string comparisons
					return None
			else:
				path = path[0 : string.rfind(path, ".")]
		return None

#------------------------------------------------------------------------------

	def recurseCopy(this, current_path, dict, copy_from, fields_template):
		for key in dict.keys():
			if type(dict[key]) is types.DictType:
				returned = this.recurseCopy(current_path + str(key) + ".", dict[key], copy_from, fields_template)
				# if there was an error, we just want it to break out of the recursion.
				if returned != None:
					return returned
			elif type(dict[key]) is types.ListType:
				pass
			else:
				format = this.getFormatOfField(current_path+str(key), fields_template)
				if format == []:
					return "Could not copy from "+current_path+str(key)
				old_components = []
				if (format[1] != "struct" and format[1] != "b") or \
					(format[1] == "struct" and format[0] == "127.25"):
					old_components = string.split(dict[key], "|")
				else:
					old_components.append(dict[key])
				new_components = []
				for i in range(len(old_components)):
					component = old_components[i]
					if component[0:5] == "THIS:": # used when we want to copy a valid from THIS new msg not a previous one (e.g. copy PAN into Track)
						new_components.append(dict[string.atoi(component[5:])])
					elif component[0 : 2] == "C:":
						copy_in = this.getCopyInFrom(component[2 : ], copy_from, fields_template)
						if this.copy_error == "":
							new_components.append(copy_in)
						else:
							return this.copy_error
					else:
						new_components.append(component)
				field_replacement = None
				if len(new_components) == 1 and type(new_components[0]) is types.DictType:
					field_replacement = new_components[0]
				else:
					field_replacement = string.join(new_components, "")
				dict[key] = field_replacement

#------------------------------------------------------------------------------

	def CopyFields (this, fields, fields_template):
		this.copy_error = ""

		this.recurseCopy("", fields, this.msgs, fields_template)

		if this.copy_error == "":
			return None
		else:
			return this.copy_error

#------------------------------------------------------------------------------

	def CopySimpleFields (this, fields, msg):		# copy values from given message
		for i in fields.keys():
			if isinstance (fields[i], types.DictType):
				for j in fields[i].keys():
					if fields[i][j][:2] == "C:":
						s = string.splitfields (fields[i][j][2:], ".")
						s_0 = string.atoi (s[0])
						if len (s) > 1:
							s_1 = string.atoi (s[1])
							fields[i][j] = msg[s_0][s_1]
						else:
							fields[i][j] = msg[s_0]
			else:
				if fields[i][:2] == "C:":
					s = string.splitfields (fields[i][2:], ".")
					s_0 = string.atoi (s[0])
					if len (s) > 1:
						s_1 = string.atoi (s[1])
						fields[i] = msg[s_0][s_1]
					else:
						fields[i] = msg[s_0]

#------------------------------------------------------------------------------

	def BuildMsg (this, fields, format, field_prefix, fields_template):
		if fields_template.has_key ("-1") and fields.has_key (-1):
			# message header
			msg = PackField (fields[-1], fields_template["-1"], 1)
			if this.debug:
				print "Packed header: %s [%s]" % (msg, BinToHexAscii (msg))
		else:
			msg = ""

		if (fields.has_key (0)) and (fields_template["FORMAT"] <> "STREAM"):
			# message type
			if fields_template["0"][5] == "BCD":
				msg = msg + AsciiToBcd (fields[0])
			elif fields_template["0"][5] == "BCD-F":
				msg = msg + AsciiToBcdF (fields[0])
			elif fields_template["0"][5] == "EBCDIC":
				msg = msg + AsciiToEbcdic (fields[0])
			else:
				msg = msg + fields[0]

		if fields_template["FORMAT"] <> "STREAM":
			# bitmap
			format = string.upper (format)
			index = string.find (format, "BITMAP-")
			if index >= 0:
				fixed_length_bitmap = 1
				nb_bitmap = string.atoi (format[index+7:])
			else:
				fixed_length_bitmap = 0
				nb_bitmap = 8
				for key in fields.keys():
					if key > 64:
						nb_bitmap = 16
						if key > 128:
							nb_bitmap = 24
							break
			b = 0
			bitmap = ""
			for i in range (1, nb_bitmap*8 + 1):
				if ((i % 64) == 1) and (not fixed_length_bitmap) and (nb_bitmap > ((i-1)/8)+8):
					b = 0x80	# first bit set, because next 8 bytes are present
				if fields.has_key (i) and (len (fields[i]) > 0):
					b = b | 1<<((8 - (i % 8)) % 8)
				if (i % 8) == 0:
					bitmap = bitmap + chr (b)
					b = 0
			if (nb_bitmap == 24) and (string.find (format, "BITMAP2") >= 0):
				# bytes 17 to 24 of the bitmap are in field 65
				fields[65] = bitmap[16:]
				bitmap = bitmap[:16]
			if string.find (format, "HEX_EBCDIC") == 0:
				msg = msg + AsciiToEbcdic (BinToHexAscii (bitmap))
			elif string.find (format, "HEX") == 0:
				msg = msg + BinToHexAscii (bitmap)
			else:
				msg = msg + bitmap

		keys = fields.keys()
		keys.sort()
		for i in keys:
			if (i >= 1) and (len (fields[i]) > 0):
				if isinstance (fields[i], types.DictType):
					field = this.BuildMsg (fields[i], fields_template[str (i)][0], "%d." % i, fields_template)
				else:
					field = fields[i]

				field_nr = field_prefix + str (i)
				msg = msg + PackField (field, fields_template[field_nr], 0)

		return msg

#------------------------------------------------------------------------------
	
	def DecodeMsg (this, msg, format, field_prefix, fields_template):
		try:
			fields = {}
			if (len (field_prefix) == 0) and fields_template.has_key ("-1"):
				# message header
				fields[-1], msg = UnpackField (msg, fields_template["-1"], 1)
				if this.debug:
					print "Unpacked header: %s [%s]" % (fields[-1], BinToHexAscii (fields[-1]))

			if (len (field_prefix) == 0) and (fields_template["FORMAT"] <> "STREAM"):
				# message type
				if fields_template["0"][5] == "BCD":
					fields[0] = BcdToAscii (msg[:2])
					msg = msg[2:]
				elif fields_template["0"][5] == "BCD-F":
					fields[0] = BcdFToAscii (msg[:2])
					msg = msg[2:]
				elif fields_template["0"][5] == "EBCDIC":
					fields[0] = EbcdicToAscii (msg[:4])
					msg = msg[4:]
				else:
					fields[0] = msg[:4]
					msg = msg[4:]
				if this.debug:
					print "Unpacked message type: %s [%s]" % (fields[0], BinToHexAscii (fields[0]))

			field_65_is_bitmap = 0
			if fields_template["FORMAT"] <> "STREAM":
				# bitmap
				format = string.upper (format)
				index = string.find (format, "BITMAP-")
				if index >= 0:
					fixed_length_bitmap = 1
					nb_bitmap = string.atoi (format[index+7:])
				else:
					fixed_length_bitmap = 0
					nb_bitmap = 8
					if string.find (format, "HEX_EBCDIC") == 0:
						b = HexAsciiToBin (EbcdicToAscii (msg[:2]))
					elif string.find (format, "HEX") == 0:
						b = HexAsciiToBin (msg[:2])
					else:
						b = msg[0]
					if (ord (b) & 1<<7) <> 0:	# first bit indicates presence of 8 more bytes
						nb_bitmap = 16
						if string.find (format, "HEX_EBCDIC") == 0:
							b = HexAsciiToBin (EbcdicToAscii (msg[16:18]))
						elif string.find (format, "HEX") == 0:
							b = HexAsciiToBin (msg[16:18])
						else:
							b = msg[8]
						if (ord (b) & 1<<7) <> 0:	# 65th bit indicates presence of 8 more bytes
							if string.find (format, "BITMAP2") >= 0:
								field_65_is_bitmap = 1
								fields[65] = None
							else:
								nb_bitmap = 24

				if string.find (format, "HEX_EBCDIC") == 0:
					bitmap = HexAsciiToBin (EbcdicToAscii (msg[:nb_bitmap*2]))
					msg = msg[nb_bitmap*2:]
				elif string.find (format, "HEX") == 0:
					bitmap = HexAsciiToBin (msg[:nb_bitmap*2])
					msg = msg[nb_bitmap*2:]
				else:
					bitmap = msg[:nb_bitmap]
					msg = msg[nb_bitmap:]
				if this.debug:
					print "Unpacking bitmap: %s [%s]" % (bitmap, BinToHexAscii (bitmap))
				for i in range (1, nb_bitmap*8 + 1):
					if (i % 8) == 1:
						b = ord (bitmap[:1])
						bitmap = bitmap[1:]
					if (b & 1<<((8 - (i % 8)) % 8)) <> 0:
						if ((i % 64) <> 1) or fixed_length_bitmap:
							fields[i] = None
			else:
				# all fields in template should be present
				for k in fields_template.keys():
					try:
						i = string.atoi (k)
						if i >= 1:
							fields[i] = None
					except:
						pass

			fields_to_unpack = 1
			while fields_to_unpack:
				keys = fields.keys()
				keys.sort()
				fields_to_unpack = 0
				for i in keys:
					if (i >= 1) and (fields[i] == None):
						field_nr = field_prefix + str (i)
						field, msg = UnpackField (msg, fields_template[field_nr], 0)
						if this.debug:
							print "Unpacked field %s: %s [%s]" % (field_nr, field, BinToHexAscii (field))

						if field_65_is_bitmap and (i == 65):
							fields[65] = field
							fields_to_unpack = 1
							for j in range (129, 193):	# bytes 17 to 24 of the bitmap are in field 65
								if (j % 8) == 1:
									b = ord (field[:1])
									field = field[1:]
								if (b & 1<<((8 - (j % 8)) % 8)) <> 0:
									fields[j] = None
						elif string.find (string.upper (fields_template[field_nr][0]), "BITMAP") >= 0:
							fields[i] = this.DecodeMsg (field, fields_template[field_nr][0], "%d." % i, fields_template)
						else:
							fields[i] = field

			if fields_template["FORMAT"] == "STREAM":
				# message type
				f = fields_template["0"][0]
				if len (f) > 2:
					fields[0] = fields[string.atoi (f[2:])]	# "C:1" indicates copy field 1
				else:
					fields[0] = "????"

		except IndexError:
			pass

		return fields

#------------------------------------------------------------------------------

	def ValidateFormat (this, path, value, fields_template):
		format = this.getFormattingTuple(path, fields_template)
		# check characters
		if format[0] == "an":			# must be alpha-numeric
			for c in value:
				if (c not in string.letters) and (c not in string.digits):
					return "Field %s: %c in %s not alpha-numeric" % (path, c, value)
		elif format[0] == "anp":		# must be alpha-numeric-pad
			for c in value:
				if (c not in string.letters) and (c not in string.digits) and (c not in string.whitespace):
					return "Field %s: %c in %s not alpha-numeric-pad" % (path, c, value)
		elif format[0] == "ans" \
		  or format[0] == "struct":	# must be alpha-numeric-special
			for c in value:
				if (ord (c) < 0x20) or (ord (c) > 0x7E):
					return "Field %s: %c in %s not alpha-numeric-special" % (path, c, value)
		elif format[0] == "ns":		# must be numeric-special
			for c in value:
				if (ord (c) < 0x20) or (ord (c) > 0x7E) or (c in string.letters):
					return "Field %s: %c in %s not numeric-special" % (path, c, value)
		elif format[0] == "z":			# must be track 2
			for c in value:
				if (c not in string.digits) and (c <> "=") and (c <> "D"):
					return "Field %s: %c in %s not allowed" % (path, c, value)
		elif format[0] == "b":			# must be binary
			pass
		else:														# must be numeric
			if format[0] == "x+n":		# credit/debit
				if value[:1] not in ("C","D"):
					return "Field %s: %c in %s not credit/debit" % (path, value[:1], value)
				else:
					v = value[1:]
			else:
				v = value

			for c in v:
				if c not in string.digits:
					return "Field %s: %c in %s not numeric" % (path, c, v)

		# check length
		if format[1] == "..":		# variable length
			if len (value) > format[2]:
				return "Field %s: length of %s > %d" % (path, value, format[2])
		else:													# fixed length
			if len (value) <> format[2]:
				return "Field %s: length of %s <> %d" % (path, value, format[2])

		# check dates and times
		check = 1
		if format[0] == "MMDDhhmmss":
			century	= "20"
			month		= value[0:2]
			day		= value[2:4]
			hour		= value[4:6]
			minute	= value[6:8]
			second	= value[8:10]
		elif format[0] == "hhmmss":
			century	= "20"
			month		= "01"
			day		= "01"
			hour		= value[0:2]
			minute	= value[2:4]
			second	= value[4:6]
		elif format[0] == "MMDD":
			century	= "20"
			month		= value[0:2]
			day		= value[2:4]
			hour		= "01"
			minute	= "01"
			second	= "01"
		elif format[0] == "YYMM":
			century	= "20"
			month		= value[2:4]
			day		= "01"
			hour		= "01"
			minute	= "01"
			second	= "01"
		elif format[0] == "CCYYMMDD" or format[0] == "YYYYMMDD":
			century	= value[0:2]
			month		= value[4:6]
			day		= value[6:8]
			hour		= "01"
			minute	= "01"
			second	= "01"
		else:
			check = 0

		if check:
			if (century <> "19") and (century <> "20"):
				return "Field %s: invalid century %s in %s" % (path, century, value)

			if (month == "00") or (month > "12"):
				return "Field %s: invalid month %s in %s" % (path, month, value)

			if (day == "00") or (day > "31"):
				return "Field %s: invalid day %s in %s" % (path, day, value)

			if (hour > "24"):
				return "Field %s: invalid hour %s in %s" % (path, hour, value)

			if (minute > "59"):
				return "Field %s: invalid minute %s in %s" % (path, minute, value)

			if (second > "59"):
				return "Field %s: invalid second %s in %s" % (path, second, value)

		return None

#------------------------------------------------------------------------------

	def recurseValidate(this, current_path, expected, actual, fields_template):
		for key in expected.keys():
			if expected[key] == "NOT_PRESENT":
				if actual.has_key(key):
					this.result.append("Field "+str(current_path+str(key))+" present but not expected")
					continue
			elif len(expected[key]) > 0:
				if not actual.has_key(key):
					this.result.append("Expected field "+str(current_path+str(key))+" not present")
					continue
				# ICC elements are list elements
				if type(actual) is types.ListType and key not in actual:
					this.result.append("Expected field "+str(current_path+str(key))+" not present")
					continue
				if type(expected[key]) is types.DictType:
					this.recurseValidate(current_path+str(key)+".", expected[key], actual[key], fields_template)
				else:
					if expected[key][:2] == "V:":
						r = this.ValidateFormat(current_path+str(key), actual[key], fields_template)
						if r <> None:
							this.result.append(r)
							continue
					else:
						format = this.getFormatOfField(current_path+str(key), fields_template)
						if format[1] == "MMDDhhmmss":	# do not compare seconds
							expected[key] = expected[key][:-2] + "??"
							if not Equal(actual[key], expected[key]):
								time = expected[key][4:-2]
								if time[2:] <> "00":
									time = `(string.atoi (time) - 1)`
									if len(time) <> 4:
										time = string.zfill(time, 4)
									expected[key] = expected[key][:4] + time + "??"
								elif time[2:] == "00" and time[:-2] <> "00":
									time = `(string.atoi (time[:-2]) - 1)` + "59"
									if len(time) <> 4:
										time = string.zfill(time, 4)
									expected[key] = expected[key][:4] + time + "??"
								
								else:
									expected[key] = "????2359??"
						
						# Compare received and expected value
						comparator_info = this.getFieldComparator(current_path+str(key), fields_template)
						if (comparator_info is None):
							if not Equal(actual[key], expected[key]):
								this.result.append ("Field "+str(current_path)+str(key)+": [%s] expected, [%s] received" % (expected[key], actual[key]))
								continue
						else:
							cmp_fn = comparator_info[1][0]
							user_defined = comparator_info[1][1]
							field_template = this.getFormattingTuple(current_path+str(key), fields_template)
							
							# Signature is: def <name>(field, field_defn, recvd, expected, user_defined=None)
							if (cmp_fn(current_path+str(key), field_template, actual[key], expected[key], user_defined) == 0):
								this.result.append ("Field "+str(current_path)+str(key)+": [%s] expected, [%s] received" % (expected[key], actual[key]))
								continue
						
#------------------------------------------------------------------------------

	def ValidateMsg (this, fields, fields_expected, fields_template):
		this.result = []

		fields_expected = this.MapFields (fields_expected, fields_template, "")

		# copy values from previous messages
		
		r = this.CopyFields (fields_expected, fields_template)
		if r <> None:
			this.result.append (r)
			return this.result

		this.recurseValidate("", fields_expected, fields, fields_template)		
	
		return this.result

#------------------------------------------------------------------------------

	def ClearSAndFQueues (this):
		print ""
		for node in this.nodes.keys():	# make sure all nodes are connected
			if this.nodes[node][0] == None:	# disconnected
				this.Connect (node)
		print "Waiting 30 seconds for TM timeout"
		time.sleep (30)

		for node in this.nodes.keys():
			print node, "..."
			connection = this.nodes[node][0]
			header_type = this.nodes[node][5]

			buf_in = ""
			while 1:
				# wait for store-and-forward message
				try:
					buf_in, msg_in = WaitForMsg (buf_in, connection, 1, header_type)
				except disconnected:
					this.Disconnect (node)
					this.Connect (node)
					connection = this.nodes[node][0]
					print "Waiting 30 seconds for TM timeout"
					time.sleep (30)
					continue

				if len (msg_in) == 0:
					break
				else:
					print "Discarded store-and-forward message"
					print "Waiting 11 seconds for next store-and-forward message"
					time.sleep (11)

#------------------------------------------------------------------------------

	def SwitchKey (this):
		return str (this.switch_key)

#------------------------------------------------------------------------------

	def LastFieldValue (this, field):  # in the format "left.0220.12"
		s = string.splitfields (field, ".")
		s_2 = string.atoi (s[2])
		if (this.msgs[s[0] + s[1]].has_key (s_2)):
			if isinstance (this.msgs[s[0] + s[1]][s_2], types.DictType):
				s_3 = string.atoi (s[3])
				if this.msgs[s[0] + s[1]][s_2].has_key (s_3):
					value = this.msgs[s[0] + s[1]][s_2][s_3]
				else:
					value = ""
			else:
				value = this.msgs[s[0] + s[1]][s_2]
		else:
			value = ""
		return value

#------------------------------------------------------------------------------

	def LocalTime (this):		# returns local time in the format HHMM
		return time.strftime ("%H%M", time.localtime (time.time()))

#------------------------------------------------------------------------------

	def LocalDate (this):		# returns local date in the format YYYYMMDD
		return time.strftime ("%Y%m%d", time.localtime (time.time()))

#------------------------------------------------------------------------------

	def DBAssert (this, query):
		result = this.db.DoSQL (query, None)
		if len (result) == 0:
			print "ERROR: SQL query <", query, "> returned nothing"
		elif len (result) > 1:
			print "ERROR: SQL query <", query, "> returned:"
			print result
		else:
			return

		if not this.test_case_error:
			this.error_count = this.error_count + 1
			if this.error_count == this.max_errors:
				print ""
				print "STOP: Maximum number of %d test cases failed" % this.max_errors
				sys.exit (1)

#------------------------------------------------------------------------------

	def DBAssertEmpty (this, query):
		result = this.db.DoSQL (query, None)
		if len (result) > 0:
			print "ERROR: SQL query <", query, "> returned:"
			print result
		else:
			return

		if not this.test_case_error:
			this.error_count = this.error_count + 1
			if this.error_count == this.max_errors:
				print ""
				print "STOP: Maximum number of %d test cases failed" % this.max_errors
				sys.exit (1)

#------------------------------------------------------------------------------

	def Disconnect (this, node):
		if this.nodes[node][0] <> None:	# connected
			conn = this.nodes[node][0]
			conn.close()
			this.nodes[node][0] = None
			if this.nodes[node][6] <> None:	# connection shared with other node
				this.nodes[this.nodes[node][6]][0] = None
			print node, "disconnected", time.strftime ("%H:%M:%S", time.localtime (time.time()))
			time.sleep (2)

#------------------------------------------------------------------------------

	def Connect (this, node):
		if this.nodes[node][0] == None:	# disconnected
			host = this.nodes[node][1]
			port_nr = this.nodes[node][2]
			sap_name = this.nodes[node][3]

			if this.nodes[node][4] == 0:	# client

				# wait for connection
				s = socket.socket (socket.AF_INET, socket.SOCK_STREAM)
				s.bind (("", port_nr))
				if sap_name == "":	# TM
					print "Waiting for connection to %s (%d)" % (node, port_nr)
				else:	# interchange
					print "Waiting for connection from %s (%s) on %d" % (node, sap_name, port_nr)
				s.listen (1)
				connection, address = s.accept()
				print "Connected from", address, time.strftime ("%H:%M:%S", time.localtime (time.time()))

			else:	# server

				# connect to interchange
				s = socket.socket (socket.AF_INET, socket.SOCK_STREAM)
				print "Connecting to %s (%s) on %s port %d" % (node, sap_name, host, port_nr)
				try:
					s.connect ((host, port_nr))
				except:
					try:
						this.PrintError("Could not connect..trying again in 10 secs")
						time.sleep(10)
						s.connect ((host, port_nr))
					except:	
						print "Could not connect"
						s.close()
						sys.exit (1)
				print "Connected"
				connection = s

			connection.setblocking (0)		# set to non-blocking mode
			this.nodes[node][0] = connection
			if this.nodes[node][6] <> None:	# connection shared with other node
				this.nodes[this.nodes[node][6]][0] = connection
			time.sleep (2)

#------------------------------------------------------------------------------

	def DoUDP (this, port_nr, string_to_send, string_to_expect, count_errors=0):
		print ""
		s = socket.socket (socket.AF_INET, socket.SOCK_DGRAM)
		print "Connecting to port %d (UDP)" % port_nr
		try:
			s.connect ((COMPUTERNAME, port_nr))
		except:
			try:
				this.PrintError("Could not connect..trying again in 10 secs")
				time.sleep(10)
				s.connect((COMPUTERNAME, port_nr))
			except:
				this.PrintError ("Could not connect")
				s.close()
				return
		print "Connected"
		conn = s
		conn.setblocking (0)		# set to non-blocking mode

		# send UDP message
		try:
			conn.send (string_to_send)
			print "Sent: %s" % string_to_send
		except error:
			this.PrintError ("Could not send:", string_to_send)
			return

		# wait for UDP message
		start = time.time()
		msg = ""
		while (len (msg) == 0) and (time.time() - start < 20):
			try:
				t = conn.recv (1024)
			except:
				pass
			else:
				msg = t
		if len (msg) == 0:
			this.PrintError ("Timeout waiting for:", string_to_expect)
			if count_errors <> 0:
				this.error_count = this.error_count + 1
				if this.error_count == this.max_errors:
					print ""
					print "STOP: Maximum number of %d test cases failed" % this.max_errors
					sys.exit (1)
			return
		if msg <> string_to_expect:
			this.PrintError ("%s expected, %s received" % (string_to_expect, msg))
			if count_errors <> 0:
				this.error_count = this.error_count + 1
				if this.error_count == this.max_errors:
					print ""
					print "STOP: Maximum number of %d test cases failed" % this.max_errors
					sys.exit (1)
		else:
			print "Received: %s" % msg

#------------------------------------------------------------------------------

	def DoTestCase (this, profile, source_node, sink_node, control_node, name, overrider, description, check_s_and_f = 1, check_eventlog_first = 1):
		if check_eventlog_first == 1:
			this.ReportEventLogMsgs() # make sure all event log messages are reported prior to start of test

		# on optional command-line parameter may be provided, if it is provided then only the test
		# cases that match the name specified will be run.  The command-line parameter must be passed to
		# the test engine using the SetTestCaseFilter function
		if (this.test_case_filter == None) or (regex.match(this.test_case_filter, name) >= 0):
			print ""
			print "----- TEST CASE", name, "-----", time.strftime ("%H:%M:%S", time.localtime (time.time())), "-----", str (this.sys_trace + 1)
			print "[%s]" % description
			print ""
			print "                         #####"
			this.test_case_error = 0

			for interaction in profile:
				if (len (interaction) >= 3) and isinstance (interaction[1], types.ListType):
					template = interaction[1]
				else:
					template = default_template
				this.AddFields (interaction[-1], template[0])

			this_profile = this.OverrideProfile (profile, overrider)
			buf = ""	# receive buffer

			for interaction in this_profile:
				if (len (interaction) >= 3) and isinstance (interaction[1], types.ListType):
					template = interaction[1]
				else:
					template = default_template

				s = string.splitfields (interaction[0], " ")

				if s[1] == EVENTLOG_MSG_TYPE:
					# override template for eventlog messages
					template = eventlog_template
					# receive eventlog message
					msg = this.GetEventLogMsg()
					if len (msg) == 0:
						this.PrintError ("Timeout:", interaction[0])
						break	
					
					fields = this.DecodeMsg (msg, template[0]["FORMAT"], "", template[0])
					print fields[0], interaction[0]
					this.msgs[s[1] + fields[0]] = fields	# remember message
					result = this.ValidateMsg (fields, interaction[-1], template[0])
					for r in result:
						this.PrintError (r)
					continue # with next part of profile

				if (s[1] == "left") and (source_node <> None) and this.nodes.has_key (source_node):
					node = source_node
				elif (s[1] == "right") and (sink_node <> None) and this.nodes.has_key (sink_node):
					node = sink_node
				else:
					this.PrintError ("Invalid node:", s[1])
					break
				if this.nodes[node][0] == None:	# disconnected
					this.Connect (node)
				conn = this.nodes[node][0]
				header_type = this.nodes[node][5]

				if s[0] == "from":	# send message
					if len (interaction[-1]) > 0:
						if (len (interaction) == 3) and isinstance (interaction[1], types.StringType):
							delay = interaction[1]
						elif (len (interaction) == 4) and isinstance (interaction[2], types.StringType):
							delay = interaction[2]
						else:
							delay = ""
						if delay[:6] == "DELAY_":
							secs = string.atoi (string.splitfields (delay, "_")[1])
							print "(sleeping for", secs, "seconds)"
							time.sleep (secs)

						fields = this.MapFields (interaction[-1], template[0], "")
						result = this.CopyFields (fields, template[0])
						if result <> None:
							this.PrintError (result)
							break

						save_icc_dict = this.iccprocessor.preprocessICCData(fields)
						msg = this.BuildMsg (fields, template[0]["FORMAT"], "", template[0])
						try:
							SendMsg (msg, conn, header_type)
						except disconnected:
							this.Disconnect (node)
							this.Connect (node)
							conn = this.nodes[node][0]
							SendMsg (msg, conn, header_type)

						#print fields[0], interaction[0]
						out = ""
						if interaction[0] == "from right":
							out = "                         ##### <--- " + str(fields[0]) + " " + str(interaction[0])
						if interaction[0] == "from left":
							left_part = str(fields[0]) + " " + str(interaction[0]) + " ---> "
							out = string.rjust(left_part, 25) + "#####"
						print out
						#we have built and sent the message, now save the message
						#in the dictionary format:
						if(save_icc_dict != None):
							#field[127][25] MUST be present, otherwise save_icc_dict would be None
							fields[127][25] = save_icc_dict
						this.msgs[s[1] + fields[0]] = fields	# remember message
					else:
						print "Send no message", interaction[0], "(sleeping for 11 seconds)"
						time.sleep (11)

				elif s[0] == "to":	# receive message
					if len (interaction[-1]) > 0:
						while 1:
							try:
								buf, msg = WaitForMsg (buf, conn, 30, header_type)
							except disconnected:
								this.Disconnect (node)
								this.Connect (node)
								conn = this.nodes[node][0]
								continue

							if len (msg) == 0:
								this.PrintError ("Timeout:", interaction[0])

								for n in this.nodes.values():	# listen on other connections
									conn = n[0]
									if conn <> None:
										header_type = n[5]
										buf = ""	# receive buffer
										try:
											buf, msg = WaitForMsg (buf, conn, 1, header_type)
										except disconnected:
											pass
										else:
											if len (msg) <> 0:
												if (source_node <> None) and (conn == this.nodes[source_node][0]):
													this.PrintError ("Unexpected message to left")
												elif (sink_node <> None) and \
													  this.nodes.has_key (sink_node) and (conn == this.nodes[sink_node][0]):
													this.PrintError ("Unexpected message to right")
												else:
													this.PrintError ("Unexpected message to unknown")

								break

							fields = this.DecodeMsg (msg, template[0]["FORMAT"], "", template[0])
							this.iccprocessor.postprocessICCData(fields)
							

							#print fields[0], interaction[0]
							out = ""
							if interaction[0] == "to right":
								out = "                         ##### ---> " + str(fields[0]) + " " + str(interaction[0])
							if interaction[0] == "to left":
								left_part = str(fields[0]) + " " + str(interaction[0]) + " <--- "
								out = string.rjust(left_part, 25) + "#####"
							print out
							
							if fields[0] <> interaction[-1][0]:	# unexpected message type

								matched = 0
								for t in template:
									if isinstance (t, types.TupleType) and (fields[0] == t[0]):
										matched = 1

										# send response defined in template
										rsp_fields = t[1]
										this.CopySimpleFields (rsp_fields, fields)
										msg = this.BuildMsg (rsp_fields, template[0]["FORMAT"], "", template[0])
										SendMsg (msg, conn, header_type)
										print rsp_fields[0], "from", s[1], "(unexpected message type)"
										break
								
								if matched <> 1:
									if (source_node <> None) and (conn == this.nodes[source_node][0]):
										this.PrintError ("Unexpected message to left")
									elif (sink_node <> None) and \
										  this.nodes.has_key (sink_node) and (conn == this.nodes[sink_node][0]):
										this.PrintError ("Unexpected message to right")
									else:
										this.PrintError ("Unexpected message to unknown")
							else:
								this.msgs[s[1] + fields[0]] = fields	# remember message

								result = this.ValidateMsg (fields, interaction[-1], template[0])
								for r in result:
									this.PrintError (r)
								break
					else:
						print "No message", interaction[0]
				else:
					this.PrintError ("Invalid direction:", s[0])
					break

			if check_s_and_f:
				time.sleep (1)
				result = this.db.DoSQL ("SELECT COUNT(*) FROM tm_trans WHERE state > 2 AND state < 7 AND draft_capture < 2", None)
				if (len (result) > 0) and (result[0][0] > 0):
					this.PrintError ("There are %d transaction(s) in the store-and-forward queue" % (result[0][0]))

			if this.test_case_error:
				this.error_count = this.error_count + 1
				if this.error_count == this.max_errors:
					print ""
					print "STOP: Maximum number of %d test cases failed" % this.max_errors
					sys.exit (1)

			print "                         #####"
			this.ReportEventLogMsgs() # report any trailing eventlog messages caused by this test

#------------------------------------------------------------------------------

	def ReportSummary (this):
		print ""
		print "-------------------------------------------------------------------------------"
		print "SUMMARY:", this.error_count, "test cases failed"
		print "-------------------------------------------------------------------------------"

#------------------------------------------------------------------------------

	def RepeatTestCases (this, test_cases):
		saved = {}
		cases = []
		for i in range (len (test_cases)):
			cases.append (TestCase (test_cases[i]))

		while 1:
			for i in range (len (test_cases)):
				if cases[i].next_interaction == 0:
					cases[i].profile = test_cases[i][0]
					cases[i].profile = this.OverrideProfile (cases[i].profile, cases[i].overrider)
					cases[i].msgs = {}
					cases[i].begin_time = time.clock()
				case = cases[i]

				interaction = case.profile[case.next_interaction]
				fields = None

				if (len (interaction) >= 3) and isinstance (interaction[1], types.ListType):
					template = interaction[1]
				else:
					template = default_template
				this.AddFields (interaction[-1], template[0])

				s = string.splitfields (interaction[0], " ")
				if s[1] == "left":
					node = case.source_node
					conn = this.nodes[node][0]
					header_type = this.nodes[node][5]
				elif (s[1] == "right") and (case.sink_node <> None) and this.nodes.has_key (case.sink_node):
					node = case.sink_node
					conn = this.nodes[node][0]
					header_type = this.nodes[node][5]
				else:
					this.PrintError ("Invalid node:", s[1])
					sys.exit (1)

				if s[0] == "from":	# send message

					fields = this.MapFields (interaction[-1], template[0], "")
					if case.next_interaction == 0:
						case.id = fields[11]	# use sys trace audit number as ID
					this.msgs = case.msgs	# so that CopyFields work correctly
					result = this.CopyFields (fields, template[0])
					if result <> None:
						this.PrintError (result)
						sys.exit (1)

					this.iccprocessor.preprocessICCData(fields)
					msg = this.BuildMsg (fields, template[0]["FORMAT"], "", template[0])
					try:
						conn.send (PutMsg (msg, header_type))
					except socket.error:
						this.PrintError ("Could not send:", fields[0], interaction[0])
						sys.exit (1)

					# print "S%s" % (fields[0]),
					case.msgs[s[1] + fields[0]] = fields	# remember message
					if case.next_interaction == len (case.profile) - 1:
						case.next_interaction = 0
					else:
						case.next_interaction = case.next_interaction + 1

				elif s[0] == "to":	# receive message

					# first look through saved messages for this connection
					if saved.has_key (node):
						for j in range (len (saved[node])):
							if saved[node][j][11] == case.id:
								fields = saved[node][j]
								# print "G%s" % (fields[0]),
								del saved[node][j]
								break

					if fields == None:
						buf = ""	# receive buffer
						buf, msg = WaitForMsg (buf, conn, 0, header_type)
						if len (msg) > 0:
							fields = this.DecodeMsg (msg, template[0]["FORMAT"], "", template[0])
							this.iccprocessor.postprocessICCData(fields)

							if fields[11] <> case.id:	# unexpected message
								if not saved.has_key (node):
									saved[node] = []
								saved[node].append (fields)
								# print "P%s" % (fields[0]),
								fields = None
							# else:
								# print "R%s" % (fields[0]),

					if fields <> None:
						case.msgs[s[1] + fields[0]] = fields	# remember message
						if case.next_interaction == len (case.profile) - 1:
							case.next_interaction = 0
							case.end_time = time.clock()
							cases[i].total_time_run = cases[i].total_time_run + case.end_time - case.begin_time
							cases[i].nr_times_run = cases[i].nr_times_run + 1
							print "%s: %f (%f)" % (case.name, case.end_time - case.begin_time, cases[i].total_time_run / cases[i].nr_times_run)
						else:
							case.next_interaction = case.next_interaction + 1

						this.msgs = case.msgs	# so that CopyFields work correctly
						result = this.ValidateMsg (fields, interaction[-1], template[0])
						for r in result:
							this.PrintError (r)
						if len (result) > 0:
							sys.exit (1)
				else:
					this.PrintError ("Invalid direction:", s[0])
					sys.exit (1)

#------------------------------------------------------------------------------

	def GetPort (this, task):
		result = this.db.DoSQL ("SELECT command_port FROM tasks WHERE tasks.task_name='%s'",task)
		return string.atoi(result[0][0])

#==============================================================================

	def MonitorEventLog(this, event_source_list=TRAN_MGR, symbolic_names={}):
		'''
		This function runs as a separate thread, reading events from the eventlog
		as they are written, and then placing the data on a FIFO queue.
		Items can be read from this queue at will
		'''
		
		###initialize variables
		# flags to tell windows how to read the event log:  from a seek position and sequentially respectively
		flags_initial	= win32evtlog.EVENTLOG_FORWARDS_READ|win32evtlog.EVENTLOG_SEEK_READ
		flags_normal	= win32evtlog.EVENTLOG_FORWARDS_READ|win32evtlog.EVENTLOG_SEQUENTIAL_READ

		# this dict converts the event type into a human readable form
		evt_dict={win32con.EVENTLOG_AUDIT_FAILURE:'EVENTLOG_AUDIT_FAILURE',\
					 win32con.EVENTLOG_AUDIT_SUCCESS:'EVENTLOG_AUDIT_SUCCESS',\
					 win32con.EVENTLOG_INFORMATION_TYPE:	'INFO',\
					 win32con.EVENTLOG_WARNING_TYPE:			'WARNING',\
					 win32con.EVENTLOG_ERROR_TYPE:			'ERROR'}

		# open the Application event log
		logtype		= 'Application'
		event_log	= win32evtlog.OpenEventLog(COMPUTERNAME,logtype)
		#win32evtlog.ClearEventLog( event_log, None )

		# create an event and attach it to the EventLog for notifications on each event written
		wait_event = win32event.CreateEvent(None, 0, 0, None)
		win32evtlog.NotifyChangeEventLog( event_log, wait_event)

		# find the place to start
		initial_record = win32evtlog.GetNumberOfEventLogRecords(event_log) + win32evtlog.GetOldestEventLogRecord(event_log) #-1

		print "\nMonitoring events logged by:", event_source_list

		# wait forever until notified of first new event logged, since ReadEventLog with flags_initial doesn't like returning None
		notified = win32event.WaitForSingleObject(wait_event, win32event.INFINITE)
		# read a list of records starting from the most recent record in the log
		try:
			events=win32evtlog.ReadEventLog(event_log, flags_initial, initial_record)
		except:
			# probably the NT bug with win32evtlog.EVENTLOG_SEEK_READ ... so must use SEQ_READ instead
			print "\nException encountered while reading eventlog.  Bug in WinNT says Microsoft (if code=87).  Darn it!\n"
			print traceback.print_exc(sys.exc_info())
			print "\nAttempting work-around:  initially you *might* trap an unexpected event or eventlog timeout your test cases....\nIn which case, put in a short pause just before the first test...\nPlease wait...\n"
			# loop through (the possibly quite extensive) eventlog until we get to the end (should be quick enough for the PleaseWait to be tiny)
			events = [1,2,3]
			while (len(events)>0):
				events=win32evtlog.ReadEventLog(event_log, flags_normal, 0)

		while (1): # run forever
			try:
				for ev_obj in events:
					# iterate through the list, adding suitable records to the queue as we go
					
					# get the event source...
					evt_src	=str(ev_obj.SourceName)
					# ...and ignore event if its source is one from the approved list
					if (evt_src in event_source_list):
						# get the other info from the eventlog record (ignoring: ev_obj.ComputerName, ev_obj.EventCategory, ev_obj.RecordNumber, etc)
						timestmp	=ev_obj.TimeGenerated.Format('%Y/%m/%d_%H:%M:%S')
						is_data	=(len(ev_obj.Data) > 0)
						evt_id	=str(winerror.HRESULT_CODE(ev_obj.EventID))
						evt_type	=str(evt_dict[ev_obj.EventType])
						evt_ins	=ev_obj.StringInserts # the insertion strings
						evt_msg	=str(win32evtlogutil.SafeFormatMessage(ev_obj, logtype))

						# manipulate this info
						# ... data logged?
						data_present="NO"
						if is_data:
							data_present="YES"
						# ... up to max 19 insertion strings (won't handle >19 properly)
						inserts=string.join(map(lambda x:str(x), evt_ins), EVENTLOG_FS)
						insertion_holes = 19
						if len(evt_ins) > 19:
							insertion_holes = 0
						else:
							insertion_holes = 19 - len(evt_ins)
						for i in range(insertion_holes):
							inserts = inserts + EVENTLOG_FS # i.e. "NOT_PRESENT" so leave blank
						# ... build symbolic name for event id, if known
						if symbolic_names.has_key(evt_id):
							evt_name = symbolic_names[evt_id]
						else:
							evt_name = SYMBOLIC_NAME_UNKNOWN

						# build the message to put on the queue
						queue_item = string.join((evt_id,evt_name,evt_type,evt_src,timestmp,inserts,data_present,evt_msg), EVENTLOG_FS) + EVENTLOG_FS

						# drop the item into the queue							
						eventlog_queue.put_nowait(queue_item)

				# get next batch of eventlog records...
				# wait for few millisecs (if timesout, goes round loop anyway since Python is slow & misses notifications sometimes...)
				notified = win32event.WaitForSingleObject(wait_event, 400)
				# read a list of records sequentially from the current position forward
				events=win32evtlog.ReadEventLog(event_log, flags_normal, 0)

			except:
				print "\nMonitorEventLog encountered unexpected exception:"
				print traceback.print_exc(sys.exc_info())

		#done (unreachable)
		win32evtlog.CloseEventLog(event_log) # close the eventlog
		
#------------------------------------------------------------------------------
		
	def StartMonitoringEventLog(this, valid_source_list, symbolic_name_dictionary):
		if this.monitor_eventlog != 1: # don't start again if already started
			this.monitor_eventlog = 1
			thread.start_new_thread(this.MonitorEventLog, (valid_source_list,), { "symbolic_names":symbolic_name_dictionary })
			time.sleep(1) # give the new thread time to start before continuing with this one
		else:
			print "\nAlready monitoring the eventlog.\n" # not an error, just a reminder!

#------------------------------------------------------------------------------
		
	def ReportEventLogMsgs(this):
		if this.monitor_eventlog:
			print ""
			time.sleep(0.5) # brief sleep: time for other thread to wake and drop last minute events into Q
			while (1):	# read the queue for eventlog messages until it is empty
				try:
					evt_info = string.split(eventlog_queue.get_nowait(), EVENTLOG_FS)
					if evt_info[1] == SYMBOLIC_NAME_UNKNOWN:
						symb_name = ""
					else:
						symb_name = ":"+evt_info[1]
					long_description = evt_info[len(evt_info)-2]
					if long_description[:31] == "<The description for Event ID (":
						long_description = ":  <?>"
					else:
						long_description = ":\n\t"+long_description
					print "Event#"+evt_info[0], "("+evt_info[2]+symb_name+")", \
							"from", evt_info[3]+long_description
				except:
					break	# the queue is empty

#------------------------------------------------------------------------------
		
	def GetEventLogMsg(this):
		if this.monitor_eventlog:
			# retrieve an expected eventlog message
			attempts = 6
			while attempts > 0:
				try:
					attempts = attempts - 1
					# try to get message, but do not wait (so retry encase we are just too quick)
					evt_info = eventlog_queue.get_nowait()
					break
				except:
					# the queue was empty, so wait then retry
					time.sleep(0.5)
					evt_info = ""		
					
			return evt_info			

		else:
			this.PrintError("Monitoring the EventLog should be enabled!", \
								 "The profile used requires eventlog messages to be monitored, but this has not been enabled.", \
								 "Use TestEngine.StartMonitoringEventLog(...), and restart tests...  Thanks!")
			sys.exit(1)

#------------------------------------------------------------------------------
		
	def SkipEventLogMsgs(this, number_to_skip):
		if this.monitor_eventlog:
			print "\nSkipping "+str(number_to_skip)+" eventlog message(s):"
			while (number_to_skip > 0):
				try:
					evt_info = string.split(eventlog_queue.get(1), EVENTLOG_FS)
					if evt_info[1] == SYMBOLIC_NAME_UNKNOWN:
						symb_name = ""
					else:
						symb_name = ":"+evt_info[1]
					print "["+str(number_to_skip)+"]\tEvent#"+evt_info[0],\
							"("+evt_info[2]+symb_name+")", "from", evt_info[3]
				except:
					# queue was empty, which is OK:  wait, then loop on
					time.sleep(0.2)
				number_to_skip = number_to_skip - 1

#==============================================================================
# An abstract base class for decoding Tag-Length-Value data
class AbstractTLV:
	LENGTH_FORMATS = \
		{
		"BCD"				: [AsciiToBcd],
		"BCD-F"			: [AsciiToBcdF],
		"EBCDIC"			: [AsciiToEbcdic],
		"HEX"				: [BinToHexAscii],
		"HEX_EBCDIC"	: [BinToHexAscii, AsciiToEbcdic],
		"ASCII"			: None
		}
	
	#---------------------------------------------------------------------------
	def __init__(this, lenlen, lenformat="ASCII", lenbase=10):
		this.lenlen = lenlen
		try:
			this.lenformatters = AbstractTLV.LENGTH_FORMATS[lenformat]
		except KeyError:
			raise "Unknown length format for TLV: "+str(lenformat)
		this.lenbase = lenbase

	#---------------------------------------------------------------------------
	def parse(this, data):
		idx = 0
		data_len = len(data)
		tlv_list = []
		while(idx < data_len):
			[tag,idx] = this.nextTag(data, idx)
			[vallen,idx] = this.nextLength(data, idx)
			val = data[idx:idx+vallen]
			idx = idx + vallen

			tlv_list.append((tag, str(vallen), val))
		
		return tlv_list

	#---------------------------------------------------------------------------
	def nextTag(this, data, idx):
		return "Unimplemented abstract method called: "+this.__class__.__name__+".nextTag()"

	#---------------------------------------------------------------------------
	def nextLength(this, data, idx):
		vallen = int(this.convertLength(data[idx:idx+this.lenlen]), this.lenbase)
		return [vallen, idx+this.lenlen]

	#---------------------------------------------------------------------------
	def convertLength(this, val):
		if (this.lenformatters is None):
			return val
		for formatter in this.lenformatters:
			val = formatter(val)
		return val
		
#==============================================================================
# A simple class for decoding Tag-Length-Value data with fixed length tags
class FixedLengthTagTLV(AbstractTLV):
	#---------------------------------------------------------------------------
	def __init__(this, taglen, lenlen, lenformat="ASCII", lenbase=10):
		this.taglen = taglen
		AbstractTLV.__init__(this, lenlen, lenformat, lenbase)

	#---------------------------------------------------------------------------
	def nextTag(this, data, idx):
		tag = data[idx:idx+this.taglen]
		return [tag, idx+this.taglen]

#==============================================================================
# A simple class for decoding Tag-Length-Value data with a list of known tags
class FixedTagSetTLV(AbstractTLV):
	#---------------------------------------------------------------------------
	def __init__(this, tagset, lenlen, lenformat="ASCII", lenbase=10):
		this.tagset = tagset
		AbstractTLV.__init__(this, lenlen, lenformat, lenbase)

	#---------------------------------------------------------------------------
	def nextTag(this, data, idx):
		for tag in this.tagset:
			tag_len = len(tag)
			if (len(data) >= tag_len):
				if (data[idx:idx+tag_len] == tag):
					return [tag, idx+tag_len]
		raise "Unmatched tag: remaining data is ["+data[idx:]+"]"
		
#==============================================================================
# A simple class for decoding Tag-Length-Value with a header

class HeaderTLV(AbstractTLV):
	#---------------------------------------------------------------------------
	def __init__(this, tlv, header, lenformat="ASCII", lenbase=10):
		this.deshdr = header
		this.tlv = tlv
		AbstractTLV.__init__(this, tlv.lenlen, lenformat, lenbase)
		
	#---------------------------------------------------------------------------
	def parse(this,data):
		this.header = ""
		if (this.deshdr!=None and this.deshdr != "" and data.startswith(this.deshdr)):
			this.header = this.deshdr	
			data = data[len(this.deshdr):]
		ret = AbstractTLV.parse(this,data)
		if (this.header != None and this.header != ""):
			ret.insert(0,this.header)
		return ret

	#---------------------------------------------------------------------------
	def nextTag(this,data,idx):
		return this.tlv.nextTag(data,idx)

#==============================================================================

# Custom comparison routines. These are expected to have the following
# signature:
#
# 	def <name>(field, field_defn, recvd, expected, user_defined=None)
#
# where:
#	field					is the field name in the template definition
#	field_defn			is the field 'definition' in the template definition
#	recvd					is the value received
#	expected				is the value expected (specified in the testcase)
#	user_defined		is optional and can be used to parameterize the 
#							comparison routine
#
# These methods must return 0 if 'recvd' and 'expected' differ
# or 1 if they are the same.
# 

#------------------------------------------------------------------------------
# Utility comparison routine for sorting lists of lists based only on
# the first 'column'
def CMP_first_column(a, b):
	return cmp(a[0], b[0])

#------------------------------------------------------------------------------
# Comparison routine for TLV data
def CompareTLV(field, field_defn, recvd, expected, tlv):
	if ((tlv is None) or (not isinstance(tlv, AbstractTLV))):
		raise "compareTLV: user defined parameter must be a "+str(AbstractTLV.__name__)+" instance"
	
	if ((recvd != expected) and ((recvd is None) or (expected is None))):
		return 0

	recvd_tlv = tlv.parse(recvd)
	expected_tlv = tlv.parse(expected)
	
	recvd_tlv.sort(CMP_first_column)
	expected_tlv.sort(CMP_first_column)
	
	if (len(recvd_tlv) != len(expected_tlv)):
		return 0
	
	for idx in range(len(recvd_tlv)):
		if (string.join(recvd_tlv[idx], "|") != string.join(expected_tlv[idx], "|")):
			return 0
	return 1
