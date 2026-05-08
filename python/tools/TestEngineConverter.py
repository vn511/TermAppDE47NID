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
import string
import sys
import types
import re
import find

#==============================================================================#
# Configuration																					 #
#==============================================================================#

config = {}

config ["ReplaceStrings"] = \
[
	# Format: Old, New 

	# Column name changes for tm_trans table 
	("source_node_key",                   "srcnode_key"),
	("source_node_sys_trace",             "srcnode_sys_trace"),
	("source_node_settlement_entity",     "srcnode_settle_entity"),
	("source_node_batch",                 "srcnode_batch"),
	("source_node_batch_exception",       "srcnode_batch_exception"),
	("source_node_date_settlement",       "srcnode_date_settle"),
	("source_node_amount_requested",      "srcnode_amount_requested"),
	("source_node_amount_approved",       "srcnode_amount_approved"),
	("source_node_amount_final",          "srcnode_amount_final"),
	("source_node_cash_requested",        "srcnode_cash_requested"),
	("source_node_cash_approved",         "srcnode_cash_approved"),
	("source_node_cash_final",            "srcnode_cash_final"),
	("source_node_fee",                   "srcnode_fee"),
	("source_node_fee_proc",              "srcnode_fee_proc"),
	("source_node_currency_code",         "srcnode_currency_code"),
	("source_node_conversion_rate",       "srcnode_conversion_rate"),
	("source_node_date_conversion",       "srcnode_date_conversion"),
	("source_node_original_data",         "srcnode_original_data"),
	("source_node_echo_data",             "srcnode_echo_data"),
	("source_node_additional_data",       "srcnode_additional_data"),
	("sink_node_req_sys_trace",           "snknode_req_sys_trace"),
	("sink_node_rev_sys_trace",           "snknode_rev_sys_trace"),
	("sink_node_adv_sys_trace",           "snknode_adv_sys_trace"),
	("sink_node_settlement_entity",       "snknode_settle_entity"),
	("sink_node_batch",                   "snknode_batch"),
	("sink_node_batch_exception",         "snknode_batch_exception"),
	("sink_node_date_settlement",         "snknode_date_settle"),
	("sink_node_amount_requested",        "snknode_amount_requested"),
	("sink_node_amount_approved",         "snknode_amount_approved"),
	("sink_node_amount_final",            "snknode_amount_final"),
	("sink_node_cash_requested",          "snknode_cash_requested"),
	("sink_node_cash_approved",           "snknode_cash_approved"),
	("sink_node_cash_final",              "snknode_cash_final"),
	("sink_node_fee",                     "snknode_fee"),
	("sink_node_fee_proc",                "snknode_fee_proc"),
	("sink_node_currency_code",           "snknode_currency_code"),
	("sink_node_conversion_rate",         "snknode_conversion_rate"),
	("sink_node_date_conversion",         "snknode_date_conversion"),
	("sink_node_original_data",           "snknode_original_data"),
	("sink_node_echo_data",               "snknode_echo_data"),
	("address_verification_data",         "addr_verification_data"),
	("address_verification_result",       "addr_verification_result"),
	("sink_node_acquiring_inst",          "snknode_acquiring_inst"),
	("sink_node_forwarding_inst",         "snknode_forwarding_inst"),
	("source_node_fee_original",          "srcnode_fee_original"),
	("sink_node_fee_original",            "snknode_fee_original"),
	("source_node_original_node",         "srcnode_original_node"),
	("source_node_original_key",          "srcnode_original_key"),
	("source_node_amount_impact",         "srcnode_amount_impact"),
	("sink_node_amount_impact",           "snknode_amount_impact"),
	("from_account_type_qualifier",       "from_acc_type_qualifier"),
	("to_account_type_qualifier",         "to_acc_type_qualifier"),
	("sink_node_card_acceptor_id",        "snknode_card_acceptor_id"),
	("source_node_batch_settlement_date", "srcnode_batch_settle_date"),
	("sink_node_batch_settlement_date",   "snknode_batch_settle_date"),
	
	# Table name changes
	("cfg_event_recorder_app_scribes",	"cfg_er_app_scribes"),
	("cfg_trend_monitoring_entities",	"cfg_trend_mon_entities"),
	("node_participants_source_nodes",	"participants_source_nodes"),
	("tm_routes_by_institution",			"tm_routes_by_inst"),
	("tm_routes_by_sink_institution",	"tm_routes_by_sink_inst"),
	("tm_trans_pending_notifications",	"tm_pending_ctrl_node_trans"),
	("tm_trans_table_history",				"tm_tv_partition_info"),
	("tm_trans_retention_data",			"tm_trans_ret"),
	("tm_trans_retention_data_1",			"tm_trans_ret_1"),
	("tm_trans_retention_data_2",			"tm_trans_ret_2"),
	("tm_business_calendars",				"tm_bus_calendars"),
	("tm_business_calendar_dates",		"tm_bus_calendar_dates"),
	("tm_business_calendar_holidays",	"tm_bus_calendar_holidays"),
	("tm_card_acceptor_batch_lookup",	"tm_cardaccptr_batch_lookup"),

	# convert invalid hexadecimal \x9\x87 to \x09\x87	
	("\\\\x(\\S)\\\\","\\\\x0\\g<1>\\\\"),
]

#------------------------------------------------------------------------------#
# Performs a sed operation on the specified file with the specified 
# replacement_string list.
def sedFile(file, replacement_strings):
	f = open (file)
	lines = f.readlines()
	f.close()
	n = open (file, "w+")
	for line in lines:
		for (old, new) in replacement_strings:
			line = re.sub(old, new, line)
		n.write (line)
	n.close()

#------------------------------------------------------------------------------#
def findAndReplace():
	print "scan & replace"
	for filename in find.find('*.py', '.'): 
		print filename
		sedFile(filename, config["ReplaceStrings"])
	
	print "done"

#==============================================================================#
# Script Entry Point																				 #
#==============================================================================#

#
# Print the script header.
#
print ""
print "=" * 78
print "Postilion Realtime Test Engine"
print "Copyright (C) Mosaic Software (UK) Ltd."
print "Bite me"
print "=" * 78
print ""

#
# Retrieve the command-line argument which should indicate the correct path
# in which the conversion should take place.
#
if (len(sys.argv) == 1):
	print "replace strings in all .py files found recursively from the"
	print "specified directory"
	print ""
	print "Usage: TestEngineConverter.py location"
	print ""
	print "  location  The location of the files"
	sys.exit(1)

config_path = sys.argv[1]

if (not os.path.exists(config_path)):
	print "Invalid location - " + config_path
	sys.exit(1)

#
# Perform the conversion.
#
cur_dir = os.getcwd()
os.chdir(config_path)

findAndReplace()

os.chdir(cur_dir)
