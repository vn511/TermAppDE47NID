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
import sys
import csv

reader = csv.reader(file(sys.argv[1]), delimiter="\t")

stats = {}
for row in reader:
	#print row
	sql = row[0]
	if (not stats.has_key(sql)):
		stats[sql] = [0,0,0,0,0,0,0,0,0]
	
	stats[sql][0] += 1
	stats[sql][1] += float(row[2])		# Prep time
	stats[sql][2] += float(row[3])		# Bind time
	stats[sql][3] += float(row[4])		# Exec time
	stats[sql][4] += float(row[5])		# Setup time
	stats[sql][5] += float(row[6])		# RS time
	stats[sql][6] += float(row[7])		# Results time
	stats[sql][7] += float(row[8])		# Commit time

keys = stats.keys()
keys.sort(lambda a, b: cmp(stats[b][0], stats[a][0]))

writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
writer.writerow(["Query", "Count", "Prep (ns)", "Bind (ns)", "Exec (ns)", "Setup (ns)", "Retr (ns)", "Results (ns)", "Commit (ns)"])
for key in keys:
	count = stats[key][0]
	avgs = [count, stats[key][1]/count, stats[key][2]/count, stats[key][3]/count, stats[key][4]/count, stats[key][5]/count, stats[key][6]/count, stats[key][7]/count]
	row = [key] + avgs
	writer.writerow(row)
