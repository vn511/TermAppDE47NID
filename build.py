import os
import sys
import Shell
import time
import RealtimeAppBuilder

#==============================================================================#
# Realtime Framework Builder Configuration
#==============================================================================#
config = {}
__MAJOR_VERSION__ = "1"
__MINOR_VERSION__ = "0004"
__YEAR__				 = time.strftime("%Y")
__TODAY__			 = time.strftime("%B") + " " + time.strftime("%d") + ", " + __YEAR__

#------------------------------------------------------------------------------#
# Project	
#------------------------------------------------------------------------------#
config["Project"] = \
	{
		"Name"							: "TermAppDE47NID",
		"Version"						: "v" + __MAJOR_VERSION__ + "." + __MINOR_VERSION__ + "-r5.5",
	}
	
#------------------------------------------------------------------------------#
# BuildEnvironment	
#------------------------------------------------------------------------------#
config["BuildEnvironment"] = \
	{
        "JDKHome"           : "C:\\Program Files\\Java\\jdk1.6.0_14",
		"OutputDir"			: ".\\build"
	}
	

#------------------------------------------------------------------------------#
# Java 	
#------------------------------------------------------------------------------#
config["Java"] = \
	{
		"BasePackage"	 		: "sps.realtime.nid",
		"SourceDirs"			: \
			[
				(".\\source\\java", RealtimeAppBuilder.INCLUDE_NO_RECURSE), 	
				(".\\source\\java\\sps", RealtimeAppBuilder.INCLUDE_NO_RECURSE), 	
				(".\\source\\java\\sps\\realtime", RealtimeAppBuilder.INCLUDE_NO_RECURSE),
				(".\\source\\java\\sps\\realtime\\nid", RealtimeAppBuilder.INCLUDE_NO_RECURSE),
                (".\\source\\java\\sps\\realtime\\nid\\cache",RealtimeAppBuilder.INCLUDE_NO_RECURSE),
				(".\\source\\java\\sps\\realtime\\nid\\message", RealtimeAppBuilder.INCLUDE_NO_RECURSE),
				(".\\source\\java\\sps\\realtime\\nid\\message\\additionalData", RealtimeAppBuilder.INCLUDE_NO_RECURSE),
				(".\\source\\java\\sps\\realtime\\nid\\message\\additionalData\\xml", RealtimeAppBuilder.INCLUDE_NO_RECURSE),
			],
		 "RegisteredClasses"         : \
         [
            "sps.realtime.nid.TermAppDE47NID"
         ],

		"OutputJarFile"			: "TermAppDE47NID.jar"
	}
	
#------------------------------------------------------------------------------#
# Database 	
#------------------------------------------------------------------------------#
config["Database"] = \
[
	(
		"realtime",
		{
			"SourceDirs"	: \
			[
				(".\\source\\sql", RealtimeAppBuilder.INCLUDE_NO_RECURSE),
			],
	               "UninstallObjects" : \
	               [
	                      ("SQL",
	                        [
							    ("STATEMENT", "EXEC sps_configDB2_sp_drop_project 'TermAppDE47NID_v1.0001_0000'"),
	                            ("STATEMENT", "DELETE FROM cfg_custom_classes WHERE unique_name='NODE INTEGRATION:TermAppDE47NID'"),
	                            ("STATEMENT", "DELETE FROM realtime.dbo.cfg_class_registry WHERE class_name='sps.realtime.nid.TermAppDE47NID'"),
	                        ]
	                      ),
	               ],
		}
	)
]
	
#------------------------------------------------------------------------------#
# Documentation	
#------------------------------------------------------------------------------#
config["Documentation"] = \
	{           	
		
		"devguide" : 
			{                 	
				"Name"			: "TermApp DE47 NID Documentation",
				"Type"			: "CHM",
				"SourceDir"		: "doc\\devguide",
				"Project"		: "dg_mapmid",
			}
	}	
#------------------------------------------------------------------------------#
# Release
#------------------------------------------------------------------------------#
config["Release"] = \
	{
		"Packaging"			 : \
		[
			("WINDOWS_ONLY", "build\\install\\standard_edition\\setup.exe", "setup.exe"),
			("WINDOWS_ONLY", "build\\install\\standard_edition\\setupc.exe", "setupc.exe"), 			
		],
	}

#==============================================================================#
# Copy Realtime Files
#==============================================================================#

# TODO: This needs to be removed once this functionality exists in RealtimeAppBuilder
# Copy across the xsd files needed for the Interface Specification build
sh		 = Shell.Shell()
	
#==============================================================================#
# Realtime Framework Builder
#==============================================================================#

# Get the target and any target arguments that are present
target = RealtimeAppBuilder.getTargetName(sys.argv)
target_args = RealtimeAppBuilder.getTargetArguments(sys.argv)
	
# Build the target project.
RealtimeAppBuilder.RealtimeAppBuilder(config).buildProject(build_target=target, build_target_args=target_args)
