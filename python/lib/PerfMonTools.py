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
import find
import string
import os
import getopt
import re
import time
import types
import RealtimeAppBuilder
import Shell

class PerfMonTools:

	#------------------------------------------------------------------------

	def __init__(this, config, task_config):
		this.config = config
		this.task_config = task_config
		this.validated = []
		this.ValidateBasicConfig()

		this.sh = Shell.Shell()
		this.java_dir = this.config["PerfmonJavaDir"]
		this.sh.makeAllDirs(this.java_dir)
		
	#------------------------------------------------------------------------
	
	def GetEnglishDescription(this, name):
		for lang_map in this.config["PerformanceText"]:
			if (lang_map[0] == "ENGLISH"):
				return lang_map[1][name]
		
		raise "No ENGLISH description for ["+name+"]"				
		
	#------------------------------------------------------------------------
	
	def GetObjectDescriptions(this):
		descriptions = {}
		
		if this.config.has_key("PerformanceCounters"):
			for object_info in this.config["PerformanceCounters"]:
				name = object_info[0]
				eng_desc = this.GetEnglishDescription(name)

				current_object = \
					{
					"Description"	: eng_desc[1],
					"Counters"		: {}
					}
				descriptions[eng_desc[0]] = current_object

				for counter_info in object_info[1]["Counters"]:
					name = counter_info[0]
					eng_desc = this.GetEnglishDescription(name)
					current_object["Counters"][eng_desc[0]] = eng_desc[1]

		return descriptions

	#------------------------------------------------------------------------

	def WriteJavaFile(this, name, content, append=0):
		flags = "w"
		if append == 1:
			flags = "a"
		f = open(name, flags)
		for line in content:
			if line is None:
				continue
			f.write(line+"\n")
		f.close()

	#------------------------------------------------------------------------

	def WriteJavaHeader(this, name):
		year = time.strftime ("%Y", time.localtime(time.time()))
		
		content = \
			[
			"/*",
			" * Copyright (c) "+year+" by ACI Worldwide, Inc.",
			" * All rights reserved.",
			" *",
			" * This software is the confidential and proprietary information",
			" * of ACI Worldwide Inc (\"Confidential Information\"). You shall",
			" * not disclose such Confidential Information and shall use it",
			" * only in accordance with the terms of the license agreement",
			" * you entered with ACI Worldwide Inc.",
			" */",
			"",
			]

		this.WriteJavaFile(name, content, append=0)

	#------------------------------------------------------------------------

	def GenStaticDeclarations(this, init):
		content = []
		for object_info in this.config["PerformanceCounters"]:
			name = object_info[0]
			if init == 0:
				content.append("	/** Object "+name+" OID singleton. */")
				content.append("	public static ObjectID "+name+" = null;")
			else:
				content.append("			"+name+" = oid_factory.getObjectIDInstance(\""+name+"\");")
			for counter_info in object_info[1]["Counters"]:
				counter_type = counter_info[1]["Type"]
				name = counter_info[0]
				if init == 0:
					if type(counter_type) is types.TupleType:
						content.append("	/** Counter "+name+" OID singleton. */")
						content.append("	public static ObjectID "+name+" = null;")
						content.append("	/** Base counter "+name+" OID singleton. */")
						content.append("	static ObjectID "+name+"_BASE = null;")
					else:
						content.append("	/** Counter "+name+" OID singleton. */")
						content.append("	public static ObjectID "+name+" = null;")
				else:
					if type(counter_type) is types.TupleType:
						content.append("			"+name+" = oid_factory.getObjectIDInstance(\""+name+"\");")
						content.append("			"+name+"_BASE = oid_factory.getObjectIDInstance(\""+name+"_BASE\");")
					else:
						content.append("			"+name+" = oid_factory.getObjectIDInstance(\""+name+"\");")
		return content

	#------------------------------------------------------------------------

	def GenDefinitions(this):
		content = []
		for object_info in this.config["PerformanceCounters"]:
			obj_const_name = object_info[0]
			def_counter = object_info[1]["DefaultCounter"]

			obj_var_name = string.lower(obj_const_name)
			content.append("			ObjectDefn "+obj_var_name+" = map.getObjectDefn(");
			content.append("				"+obj_const_name+",");
			content.append("				DetailLevel.PERF_DETAIL_"+object_info[1]["DetailLevel"]+",");
			content.append("				"+def_counter+",");
			content.append("				"+object_info[1]["AllowInstances"]+");");
			content.append("");

			found_def_counter = 0
			for counter_info in object_info[1]["Counters"]:
				counter_type = counter_info[1]["Type"]
				ctr_const_name = counter_info[0]

				if ctr_const_name == def_counter:
					found_def_counter = 1

				ctr_var_name = string.lower(ctr_const_name)
				scale = counter_info[1]["DefaultScale"]
				try:
					int(scale)
					# Numeric scale, leave it as is
				except ValueError:
					scale = "Scale."+scale
				if type(counter_type) is types.TupleType:
					content.append("			CounterDefn "+ctr_var_name+" = "+obj_var_name+".getCounterDefn(");
					content.append("				"+ctr_const_name+",");
					content.append("				"+scale+",");
					content.append("				DetailLevel.PERF_DETAIL_"+object_info[1]["DetailLevel"]+",");
					content.append("				CounterType."+counter_info[1]["Type"][0]+",");
					content.append("				"+ctr_const_name+"_BASE,");
					content.append("				CounterType."+counter_info[1]["Type"][1]+");");
					content.append("");
				else:
					content.append("			CounterDefn "+ctr_var_name+" = "+obj_var_name+".getCounterDefn(");
					content.append("				"+ctr_const_name+",");
					content.append("				"+scale+",");
					content.append("				DetailLevel.PERF_DETAIL_"+object_info[1]["DetailLevel"]+",");
					content.append("				CounterType."+counter_info[1]["Type"]+");");
					content.append("");

			if found_def_counter == 0 and def_counter != "null":
				print "Error: Default counter '"+def_counter+"' is unrecognized."
				print "Aborting build."
				sys.exit(1)

		return content

	#------------------------------------------------------------------------

	def ValidateBasicConfig(this):
		if "BASIC" in this.validated:
			return

		if not this.config.has_key("PerfmonOutputDir"):
			this.config ["PerfmonOutputDir"] = "build\\java"

		if not this.config.has_key("PerfmonResourcesPrefix"):
			this.config["PerfmonResourcesPrefix"] = "Resources"

		if not this.config.has_key("PerfmonDefnsClass"):
			this.config["PerfmonDefnsClass"] = "PerfDefns"

		if not this.config.has_key("PerfmonPackage"):
			this.config ["PerfmonPackage"] = this.config["Package"] + ".perfmon"

		this.config ["PerfmonJavaDir"] = this.config ["PerfmonOutputDir"]+"\\"+this.PackageToDirName(this.config["PerfmonPackage"])

		this.validated.append("BASIC")

	#------------------------------------------------------------------------

	def ValidateCounterConfig(this):
		if "COUNTERS" in this.validated:
			return

		#
		# Build a list of names that should have descriptions and help
		#
		names = []
		for object_info in this.config["PerformanceCounters"]:
			names.append(object_info[0])
			for counter_info in object_info[1]["Counters"]:
				names.append(counter_info[0])
				counter_type = counter_info[1]["Type"]
				if type(counter_type) is types.TupleType:
					names.append(counter_info[0]+"_BASE")

		#
		# Build a map of names based on the list. This allows us to
		# detect duplicate names.
		#
		names_map = {}
		for name in names:
			if names_map.has_key(name):
				print "Error: Duplicate name '"+name+"'. Names must be unique."
				print "Aborting build."
				sys.exit(1)
			names_map[name] = 1

		#
		# Check that all names have an associated description and help text
		# for each language.
		#
		for name in names:
			for lang_entry in this.config["PerformanceText"]:
				language = lang_entry[0]
				if not lang_entry[1].has_key(name):
					print "Error: No descriptive entry for '"+name+"' for"
					print "       language '"+language+"'."
					print "Aborting build."
					sys.exit(1)

		this.validated.append("COUNTERS")

	#------------------------------------------------------------------------

	def BuildInstaller(this):
		resources_prefix = this.config["PerfmonResourcesPrefix"]
		fq_resources_prefix = this.config["PerfmonPackage"]+"."+resources_prefix
		perf_installer = "Installer"
		perf_installer_java = this.java_dir+"\\"+perf_installer+".java"

		if this.config.has_key("Task") and this.config["Task"] is not None:
			component = '"'+this.config["Task"]+'"'
		else:
			print "Error: Can't build installer without a task name"
			print "Aborting build."
			sys.exit(1)

		# We might want to allow the user to suppress the generation of the Installer
		node_installer = 0
		if (this.task_config is None):
			node_installer = 0
			task_type = '"Other"'
		elif this.task_config["TaskType"] == RealtimeAppBuilder.TASK_TYPE_INTERCHANGE:
			node_installer = 1
			task_type = '"Interchange"'
		elif this.task_config["TaskType"] == RealtimeAppBuilder.TASK_TYPE_TERMINAL:
			node_installer = 1
			task_type = '"Terminal"'

		if node_installer == 1:
			driver_perfdefns = "null"
			if this.config.has_key("PerformanceCounters") and \
				this.config.has_key("PerfmonPackage") and this.config["PerfmonPackage"] is not None and \
				this.config.has_key("PerfmonDefnsClass") and this.config["PerfmonDefnsClass"] is not None:
				driver_perfdefns = '"'+this.config ["PerfmonPackage"] + "."+this.config ["PerfmonDefnsClass"]+'"'

		this.WriteJavaHeader(perf_installer_java)

		content = \
			[
			"package "+this.config["PerfmonPackage"]+";",
			""
			]

		if node_installer == 1:
			content = content + \
				[
				"import postilion.realtime.sdk.node.perfmon.*;",
				""
				]
		else:
			content = content + \
				[
				"import postilion.realtime.sdk.util.perfmon.*;",
				""
				]

		content = content + \
			[
			"/**",
			" * This class is automatically generated.",
			" */",
			"public class "+perf_installer,
			"{",
			"	private static final String COMPONENT_NAME = "+component+";"
			]

		if node_installer == 1:
			content = content + \
				[
				"	private static final String TASK_TYPE      = "+task_type+";",
				"	private static final String PERF_DEFNS     = "+driver_perfdefns+";"
				]

		content = content + \
			[
			"",
			"	private static void showUsage(String err)",
			"	{",
			"		System.out.println(err);",
			"		System.out.println();",
			"		System.out.println(\"Usage: Installer <-install|-uninstall>\");",
			"	}",
			""
			]

		if node_installer == 0:
			content = content + \
				[
				"	/*-------------------------------------------------------------------*/",
				"	",
				"	public static void uninstall()",
				"	{",
				"		System.out.println(\"Uninstalling counters for '\"+COMPONENT_NAME+\"'...\");",
				"		",
				"		try",
				"		{",
				"			boolean success = RegistryManager.uninstall(COMPONENT_NAME);",
				"			System.out.println(\"Uninstallation completed without errors\");",
				"		}",
				"		catch(RegistryManager.RegistryError e)",
				"		{",
				"			System.out.println(\"A registry access error occurred: \"+e.getMessage());",
				"		}",
				"		catch(Throwable e)",
				"		{",
				"			e.printStackTrace();",
				"		}",
				"	}",
				"	",
				"	/*-------------------------------------------------------------------*/",
				"	",
				"	public static void install()",
				"	{",
				"		System.out.println(\"Installing counters for '\"+COMPONENT_NAME+\"'...\");",
				"		",
				"		try",
				"		{",
				"			// Touch the counter definitions",
				"			PerfDefns.register();",
				"",
				"			// Initialize the perfmon framework",
				"			PerfMapManager.initialize();",
				"",
				"			System.out.println(\"Installation completed without errors\");",
				"			",
				"			IPerfMapMetaData meta_data = PerfMapManager.getMapMetaData(COMPONENT_NAME);",
				"			int objects = meta_data.getPerformanceObjectsCount();",
				"			int counters = meta_data.getPerformanceCountersCount();",
				"			int items = objects+counters;",
				"			System.out.println(\"Installed \"+items+\" performance item(s) (\"+objects+\" object(s), \"+counters+\" counter(s))\");",
				"			System.out.println(\"Counters are indexed from \"+meta_data.getBaseIndex());",
				"		}",
				"		catch(RegistryManager.RegistryError e)",
				"		{",
				"			System.out.println(\"A registry access error occurred: \"+e.getMessage());",
				"		}",
				"		catch(Throwable e)",
				"		{",
				"			e.printStackTrace();",
				"		}",
				"	}",
				"	"
				]

		content = content + \
			[
			"	public static void main(String[] args)",
			"	{",
 			"		if (args == null || args.length < 1)",
			"		{",
			"			showUsage(\"Insufficient arguments\");",
			"			System.exit(-1);",
			"		}",
			"		",
			"		String sw = args[0];",
			"		if (sw.equalsIgnoreCase(\"-install\"))",
			"		{"
			]

		if node_installer == 1:
			content = content + \
				[
				"			postilion.realtime.sdk.node.perfmon.Installer.install(COMPONENT_NAME, TASK_TYPE, PERF_DEFNS);"
				]
		else:
			content = content + \
				[
				"			install();"
				]

		content = content + \
			[
			"		}",
			"		else if (sw.equalsIgnoreCase(\"-uninstall\"))",
			"		{"
			]

		if node_installer == 1:
			content = content + \
				[
				"			postilion.realtime.sdk.node.perfmon.Installer.uninstall(COMPONENT_NAME);",
				]
		else:
			content = content + \
				[
				"			uninstall();"
				]

		content = content + \
			[
			"		}",
			"		else",
			"		{",
			"			showUsage(\"Unknown switch '\"+sw+\"'\");",
			"		}",
			"	}",
			"}"
			]

		this.WriteJavaFile(perf_installer_java, content, append=1)

	#------------------------------------------------------------------------

	def BuildPerfDefns(this):
		this.ValidateCounterConfig()

		resources_prefix = this.config["PerfmonResourcesPrefix"]
		fq_resources_prefix = this.config["PerfmonPackage"]+"."+resources_prefix
		perf_defns = this.config["PerfmonDefnsClass"]
		perf_defns_java = this.java_dir+"\\"+perf_defns+".java"

		if this.config.has_key("Task") and this.config["Task"] is not None:
			component = '"'+this.config["Task"]+'"'
		else:
			component = "postilion.realtime.sdk.env.App.getName()"

		this.WriteJavaHeader(perf_defns_java)

		content = \
			[
			"package "+this.config["PerfmonPackage"]+";",
			"",
			"import postilion.realtime.sdk.util.perfmon.*;",
			"",
			"/**",
			" * This class is automatically generated.",
			" */",
			"public class "+perf_defns,
			"	extends APerfDefns",
			"{",
			"	private static "+perf_defns+" instance;",
			""
			]
			
		#
		# Generate the static Object and Counter ID members
		#
		content += this.GenStaticDeclarations(init=0)
	
		content += \
			[
			"",
			"	/*--------------------------------------------------------------------------*/",
			"",
			"	public "+perf_defns+"()",
			"	{",
			"		// We must initialize our instance handle here because",
			"		// dynamic code may instantiate this class without going",
			"		// via the getInstance() method",
			"		synchronized("+perf_defns+".class)",
			"		{",
			"			instance = this;",
			"		}",
			"	}",
			"",
			"	/*--------------------------------------------------------------------------*/",
			"",
			"	protected String getComponentName()",
			"	{",
			"		return "+component+";",
			"	}",
			"",
			"	/*--------------------------------------------------------------------------*/",
			"",
			"	protected String getResourceClassPrefix()",
			"	{",
			"		return \""+fq_resources_prefix+"\";",
			"	}",
			"",
			"	/*--------------------------------------------------------------------------*/",
			"",
			"	protected void initialize(PerfMap map, ObjectIDFactory oid_factory)",
			"	{"
			]

		#
		# Initialize the Object and Counter ID members
		#
		content += this.GenStaticDeclarations(init=1)

		#
		# Initialize the Object and Counter registrations
		#
		content += this.GenDefinitions()

		content += \
			[
			"	}",
			"",
			"	/*--------------------------------------------------------------------------*/",
			"",
			"	/**",
			"	 * Convenience method for retrieving a {@link PerfObject} instance",
			"	 * based on an {@link ObjectID}.",
			"	 * <P>",
			"	 * Multiple calls to this method are guaranteed to return the",
			"	 * same instance.",
			"	 * <P>",
			"	 * This is equivalent to calling ",
			"	 * <code>{@link #getInstance()}.{@link APerfDefns#getObjectByID(ObjectID)}</code>.",
			"	 * @param id",
			"	 * 	The ID of the performance object to retrieve.",
			"	 * @return",
			"	 * 	A {@link PerfObject} instance associated with the",
			"	 * 	ID provided within the namespace of the underlying",
			"	 * 	{@link PerfMap} instance for this component.",
			"	 */",
			"	public static PerfObject getObject(ObjectID id)",
			"	{",
			"		return getInstance().getObjectByID(id);",
			"	}",
			"",
			"	/*--------------------------------------------------------------------------*/",
			"",
			"	/**",
			"	 * Convenience method for registering performance definitions.",
			"	 * <P>",
			"	 * This method is idempotent.",
			"	 * <P>",
			"	 * This is equivalent to calling ",
			"	 * <code>{@link #getInstance()}.{@link APerfDefns#registerDefinitions()}</code>.",
			"	 */",
			"	public static void register()",
			"	{",
			"		getInstance().registerDefinitions();",
			"	}",
			"",
			"	/*--------------------------------------------------------------------------*/",
			"",
			"	/**",
			"	 * A pseudo-singleton static accessor.",
			"	 * <P>",
			"	 * Multiple instances of this class are legal but compile-time access to ",
			"	 * instances of this class should make use of this method to minimize",
			"	 * the need to reinitialize and re-register instances of this class.",
			"	 * <P>",
			"	 * Dynamic code is free to instantiate this class directly, by-passing",
			"	 * this mechanism, but then it falls to the caller to ensure registration",
			"	 * occurs. ",
			"	 * <P>",
			"	 * After the first call to this method the caller is responsible for",
			"	 * finalizing map registrations with a call to",
			"	 * {@link PerfMapManager#initialize()}.",
			"	 * @return",
			"	 * 	A pseudo-singleton of this class.",
			"	 */",
			"	public static synchronized APerfDefns getInstance()",
			"	{",
			"		if (instance == null)",
			"		{",
			"			new "+perf_defns+"();	// This sets the instance handle",
			"			instance.registerDefinitions();",
			"		}",
			"",
			"		return instance;",
			"	}",
			"}"
			]

		this.WriteJavaFile(perf_defns_java, content, append=1)

	#------------------------------------------------------------------------

	def BuildLanguageResource(this, language, id_map):
		this.ValidateCounterConfig()

		resources_prefix = this.config["PerfmonResourcesPrefix"]
		perf_defns = this.config["PerfmonDefnsClass"]
		class_name = resources_prefix+language
		lang_resource_java = this.java_dir+"\\"+class_name+".java"

		this.WriteJavaHeader(lang_resource_java)

		content = \
			[
			"package "+this.config["PerfmonPackage"]+";",
			"",
			"import java.util.*;",
			"import postilion.realtime.sdk.util.perfmon.*;",
			"",
			"/**",
			" * This class is automatically generated.",
			" */",
			"public class "+class_name,
			"	extends ALanguageResources",
			"{",
			"	private static final String language_code;",
			"",
			"	private static Hashtable resources;",
			"",
			"	public "+class_name+"()",
			"	{",
			"		super(language_code, resources);",
			"	}",
			"",
			"	static",
			"	{",
			"		// Look up the language code for this language",
			"		language_code = Language.getLanguageCode(\""+language+"\");",
			"",
			"		// Construct a table of resources mapping object ids to",
			"		// their language specific details",
			"		resources = new Hashtable();",
			""
			]

		this.WriteJavaFile(lang_resource_java, content, append=1)

		#
		# Populate the resources hashtable
		#
		content = []
		keys = id_map.keys()
		keys.sort()
		for id in keys:
			content.append("		resources.put(")
			content.append("			"+perf_defns+"."+id+",")
			content.append("			new LanguageResource(")
			content.append("				language_code,")
			content.append("				\""+id_map[id][0]+"\",")
			content.append("				\""+id_map[id][1]+"\"));")

		this.WriteJavaFile(lang_resource_java, content, append=1)

		content = \
			[
			"	}",
			"}"
			]

		this.WriteJavaFile(lang_resource_java, content, append=1)

	#------------------------------------------------------------------------

	def BuildLanguageResources(this):
		this.ValidateCounterConfig()

		for lang_entry in this.config["PerformanceText"]:
			this.BuildLanguageResource(lang_entry[0], lang_entry[1])

	#------------------------------------------------------------------------

	def BuildCounterExtensions(this, base_package):
		node_perf_ext = "PerfDefnsLoader"
		node_perf_ext_java = this.java_dir+"\\"+node_perf_ext+".java"

		this.WriteJavaHeader(node_perf_ext_java)
		
		content = \
			[
			"package "+this.config["PerfmonPackage"]+";",
			"",
			"import postilion.realtime.sdk.node.perfmon.*;",
			"",
			"/**",
			" * This class is automatically generated.",
			" */",
			"public class "+node_perf_ext,
			"	extends APerfDefnsLoader",
			"{"
			]
			
		if (base_package is not None):
			content += \
				[
				"	protected String getBasePackage()",
				"	{",
				"		return \""+base_package+".perfmon\";",
				"	}"
				]
		
		content += \
			[
			"}"
			]

		this.WriteJavaFile(node_perf_ext_java, content, append=1)

	#------------------------------------------------------------------------

	def Build(this):
		this.ValidateCounterConfig()

		this.BuildPerfDefns()
		this.BuildLanguageResources()

		core_pkgs = \
			[
			"postilion.realtime.apps.tranmgr.perfmon",
			"postilion.realtime.sdk.node.perfmon"
			]

		if this.config ["PerfmonPackage"] not in core_pkgs:
			this.BuildInstaller()

		if this.config.has_key("ExtendedPackage"):
			this.BuildCounterExtensions(this.config["ExtendedPackage"]);

	#------------------------------------------------------------------------

	def PackageToDirName(this, package):
		return string.replace(package, ".", "\\")
