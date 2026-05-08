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
import sys
import string
import os.path

class SQLSplitter:
	
	#---------------------------------------------------------------------------#
	# Creates a new instance of SQLSplitter and initializes class variables.
	def __init__(this, datasource, files_in, output_dir, output_ext):

		this.datasource = datasource
		this.file_list = files_in
		this.output_dir = output_dir
		this.output_ext = output_ext

		this.re_begin_object = re.compile("--\[BEGIN OBJECT: NAME\((\S+?)\) GROUP\((\S+?)\) TYPE\((\S+?)\) ID\((\d+)\)( DATASOURCE\((\S+?)\))?( VERSION\((\S+?)\))?\]--")
		this.re_dependencies = re.compile("--\[DEPENDENCIES=\((.*)\)\]--")
		this.re_end_object = re.compile("--\[END OBJECT: ID\((\d+)\)\]--")
		this.re_begin_any_id = re.compile("--\[BEGIN .* ID\((\d+)\)\]--")
		this.re_end_any_id = re.compile("--\[END (\S+) ID\(\d+\)\]--")

		this.object_groups = {}
		this.object_names = {}

		this.warnings = []	
		this.errors = []
		
	#---------------------------------------------------------------------------#
	def getObjectGroups(this):
		return this.object_groups
		
	#---------------------------------------------------------------------------#
	def newObjectDefinition(this):
		return \
			{
			"NAME"			:	None,
			"GROUP"			:	None,
			"TYPE"			:	None,
			"ID"				:	None,
			"DEFN"			:	[],
			"DEPENDENCIES"	:	None,
			"IDRANGESIZE"	:  1
			}

	#---------------------------------------------------------------------------
	# Checks the objects in the dictionary for dependencies. If any are
	# found then all objects in the dictionary are assigned new IDs
	# based on the result of performing a topological sort using the
	# dependencies.
	def checkDependencies(this, obj_dict):
		# While we check whether dependencies are even present, we may as well
		# create a map mapping object names to their meta information 
		# so we can retrieve them again for sorting if we do need to perform
		# the sort
		initial_id = None
		objects_by_name = {}
		has_deps = False
			
		for obj_id in obj_dict.keys():
			if (obj_dict[obj_id]["DEPENDENCIES"] is not None):
				has_deps = True
			objects_by_name[string.upper(obj_dict[obj_id]["NAME"])] = obj_dict[obj_id]
			if ((initial_id is None) or (obj_id < initial_id)):
				initial_id = obj_id
				
		if (not has_deps):
			# We have no dependencies to enforce order, preserve the input
			# order
			return obj_dict

		# Create a working map, mapping a name to it's dependencies
		dependencies = {}

		for obj_id in obj_dict.keys():
			obj_name = string.upper(obj_dict[obj_id]["NAME"])
			dependencies[obj_name] = []

		for obj_id in obj_dict.keys():
			obj_name = string.upper(obj_dict[obj_id]["NAME"])
			if (obj_dict[obj_id]["DEPENDENCIES"] is not None):
				for dependent in obj_dict[obj_id]["DEPENDENCIES"]:
					# Add the dependent only if it exists in the dependency map
					# and it isn't referencing itself
					dependent = string.upper(dependent)
					if (dependencies.has_key(dependent) and (dependent != obj_name)):
						dependencies[obj_name].append(dependent)

		# We iterate until there are no changes during
		# an iteration. At that point we're either done (empty list)
		# or we have a cycle (non-empty list)
		ordered_list = []
		ordered_items = {}
		while(True):
			dep_keys = dependencies.keys()
			orig_list_size = len(dep_keys)
			
			changes = False
			for item in dep_keys:
				# Check if any of the dependencies exist in the ordered list
				new_deps = []
				for dep in dependencies[item]:
					if (not ordered_items.has_key(dep)):
						new_deps.append(dep)
			
				dependencies[item] = new_deps
				if (len(dependencies[item]) == 0):
					# This proc has no dependencies in the remaining procs
					ordered_list.append(item)
					ordered_items[item] = 1
					# Remove the item since we've ordered it
					del dependencies[item]
					changes = True

			if (not changes):
				break
		
		if (len(dependencies) > 0):
			# We have a cycle
			for k in dependencies.keys():
				print k, ":", dependencies[k]
			raise "Cycle detected"

		new_object_dict = {}
		new_id = initial_id
		for name in ordered_list:
			new_object_dict[new_id] = objects_by_name[name]
			new_object_dict[new_id]["ID"] = new_id
			new_id = new_id + new_object_dict[new_id]["IDRANGESIZE"]

		return new_object_dict

	#---------------------------------------------------------------------------#
	# Parses the input file and sorts the various object types into dictionaries,
	# which are then sorted based on dependencies or IDs.
	def processFiles(this):
		for file in this.file_list:
			f = open(file, "r")
			try:
				this.processFile(f)
			finally:
				f.close()
		
	#---------------------------------------------------------------------------#
	# Writes the collated and sorted objects out to appropriate script files
	def writeCollatedScripts(this, datasource):
		for object_type in this.object_groups.keys():
			object_dict = this.checkDependencies(this.object_groups[object_type])	
			this.writeScript(datasource, object_dict, string.lower(object_type))
		
	#---------------------------------------------------------------------------#
	# Parses the input file and sorts the various object types into dictionaries,
	# which are then sorted and written to separate files.
	def splitAndSort(this, datasource):
		this.processFiles()			
		this.writeCollatedScripts(datasource)
		
	#---------------------------------------------------------------------------#
	def processFile(this, input_file):
		# This method will currently discard all text which is not enclosed
		# within an object begin and end tag.		
		current_object_defn = this.newObjectDefinition()
		waiting_for_begin_object = True
		
		for line in input_file.readlines():		
			# Check for a begin or end tag
			obj_begin_tag = this.re_begin_object.search(line)
			obj_end_tag = this.re_end_object.search(line)
			
			if (obj_begin_tag is not None):
				# Start of a new object, save it's info
				current_object_defn["NAME"] = obj_begin_tag.group(1)
				current_object_defn["GROUP"] = obj_begin_tag.group(2)
				current_object_defn["TYPE"] = obj_begin_tag.group(3)
				current_object_defn["ID"] = int(obj_begin_tag.group(4))
				current_object_defn["FILE"] = input_file.name

				if string.find(line, "DATASOURCE") <> -1:
					current_object_defn["DATASOURCE"] = obj_begin_tag.group(6)

				if string.find(line, "VERSION") <> -1:
					current_object_defn["VERSION"] = obj_begin_tag.group(8)					
				
				obj_dependencies_tag = this.re_dependencies.search(line)
				if (obj_dependencies_tag is not None):
					dep_str = obj_dependencies_tag.group(1)
					if (dep_str.strip() != ""):
						dep_list = dep_str.split(",")
						current_object_defn["DEPENDENCIES"] = []
						for dep in dep_list:
							current_object_defn["DEPENDENCIES"].append(dep.strip())
						if (len(current_object_defn["DEPENDENCIES"]) == 0):
							current_object_defn["DEPENDENCIES"] = None

				waiting_for_begin_object = False
				
			if (waiting_for_begin_object):
				# The void between objects. Skip it.
				continue

			# Before we store the line check if it includes an inner object/attrib
			# definition, with an ID, and bump the reserved ID range.			
			m = this.re_begin_any_id.search(line)
			if (m is not None):
				current_object_defn["IDRANGESIZE"] = current_object_defn["IDRANGESIZE"] + 1

			current_object_defn["DEFN"].append(line.rstrip())

			if (obj_end_tag is not None):
				# End of the current object, save and start a new one
				if (not this.object_groups.has_key(current_object_defn["GROUP"])):
					this.object_groups[current_object_defn["GROUP"]] = {}
										
				if this.object_groups[current_object_defn["GROUP"]].has_key(current_object_defn["ID"]):
					
					duplicate = this.object_groups[current_object_defn["GROUP"]][current_object_defn["ID"]]
					
					this.errors.append("Duplicate object ID detected for objects '" + current_object_defn["NAME"] + "' " + \
						"(in file: " + current_object_defn["FILE"] + ") and '" + \
						duplicate["NAME"] + "' (in file: " + duplicate["FILE"] + ") " + \
						"[ID: " + str(current_object_defn["ID"]) + "]")
					
				if this.object_names.has_key(current_object_defn["NAME"].lower()):
					
					# The name of data and SQL object types need not be checked for conflicting names
					# as the object name doesn't mean anything for these types.
					if (current_object_defn["TYPE"] in ["SQL", "DATA"]):
						pass
					else:	
						
						duplicate_id = this.object_names[current_object_defn["NAME"].lower()]
						duplicate = this.object_groups[current_object_defn["GROUP"]][duplicate_id]
						
						this.errors.append("Duplicate object name detected for " + current_object_defn["GROUP"] + \
							" objects with IDs '" + str(current_object_defn["ID"]) + "' " + \
							"(in file: " + current_object_defn["FILE"] + ") and '" + \
							str(duplicate_id) + "' (in file: " + duplicate["FILE"] + ") " + \
							"[NAME: " + str(current_object_defn["NAME"]) + "]")
					
				this.object_groups[current_object_defn["GROUP"]][current_object_defn["ID"]] = current_object_defn			
				this.object_names[current_object_defn["NAME"].lower()] = current_object_defn["ID"]
				
				current_object_defn = this.newObjectDefinition()
				waiting_for_begin_object = True
		
	#---------------------------------------------------------------------------#
	# Writes a script using the specified object dictionary (obj_dict) and the
	# filename suffix (filename_suffix) which is appended to the input filename.
	def writeScript(this, datasource, obj_dict, filename_suffix):
		file_out_name = os.path.join(this.output_dir, 'dbscript_' + datasource + "_" + filename_suffix + '.' + string.lower(this.output_ext))
		file_out = open(file_out_name, "w+")
		
		filter_comments = False
		if (string.lower(this.output_ext) == "db2sql"):
			filter_comments = True
		
		obj_ids = obj_dict.keys()
		obj_ids.sort(this.cmpObjectIds)
		
		for obj_id in obj_ids:
			# Write a new header, this may or may not have changed
			oname = obj_dict[obj_id]["NAME"]
			ogroup = obj_dict[obj_id]["GROUP"]
			otype = obj_dict[obj_id]["TYPE"]
			deps = obj_dict[obj_id]["DEPENDENCIES"]
			odeps = ""
			attrib_id = obj_id + 1
			line = "--[BEGIN OBJECT: NAME(%s) GROUP(%s) TYPE(%s) ID(%d)" % (oname, ogroup, otype, obj_id)
			if (deps is not None):
				odeps = "[DEPENDENCIES=("+string.join(deps, ", ")+")]--"
			if (obj_dict[obj_id].has_key("DATASOURCE")):
				odatasource = obj_dict[obj_id]["DATASOURCE"]
				line += " DATASOURCE(%s)" % (odatasource)
			if (obj_dict[obj_id].has_key("VERSION")):
				oversion = obj_dict[obj_id]["VERSION"]
				line += " VERSION(%s)" % (oversion)
			
			line += "]--%s" % (odeps)
			
			file_out.write(line + "\n")
			for line in obj_dict[obj_id]["DEFN"][1:-1]:
				if (filter_comments and ((otype == "PROCEDURE") or (otype == "FUNCTION")) and ((string.find(line, "PRIVILEGE") == -1) and (string.find(line, "EXTRA") == -1))):
					line = re.sub("--.*$", "", line)
					if (line.strip() == ""):
						continue
				if (this.re_begin_any_id.search(line) is not None):
					# Update the ID value for this attribute
					line = re.sub(" ID\(\d+\)\]", " ID("+str(attrib_id)+")]", line)
					attrib_id = attrib_id + 1
				line = re.sub(this.re_end_any_id, "--[END \g<1> ID("+str(attrib_id-1)+")]--", line)	
					
				file_out.write(line + "\n")
			line = "--[END OBJECT: ID(%d)]--" % (obj_id)
			file_out.write(line + "\n")
			file_out.write("\n\n\n")
			
		file_out.close()

	#---------------------------------------------------------------------------#
	# Compare function to compare the object id's as long values instead of
	# strings.
	def cmpObjectIds(this, a, b):
		return cmp(long(a), long(b))
		
	#---------------------------------------------------------------------------#
	def getWarnings(this):
		return this.warnings	
		
	#---------------------------------------------------------------------------#
	def getErrors(this):
		return this.errors	
	
#==============================================================================#
