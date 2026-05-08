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
import re
import os
import sys
from postilion.realtime.apps.systeminfo.collector.process import ProcessCommand
from postilion.realtime.apps.systeminfo.composite import Section, Property

class Collector:
   """AIX Collector"""

   def collect(this, root_section):
      aix_root_section = root_section
      # get filename off the input pipe
      this.file_name = raw_input()
      this.__getOSLevelAndPrtConf(aix_root_section)
      this.__getJavaVersions(aix_root_section)
      this.__getDiskInformation(aix_root_section)
      
      out_file = open(this.file_name, "w+")
      out_file.write(str(aix_root_section))
      out_file.flush()
      out_file.close()
      
      return aix_root_section

   def getServices(this, root_section):
      svcs_root = root_section
      # get filename off the input pipe
      this.file_name = raw_input()
      
      exit_status, output = this.__executeAndRead("lssrc -g postilion | awk ' NR > 1 { print $1\",\"$3 }'")
      if exit_status != 0:
         this.__errExit(exit_status, output)

      for svc in output:
         (svc_name,svc_status) = svc.split(",",1)
         svc_section = Section(svc_name)
         svc_section.add(Property("Status", svc_status.strip('\n')))
         exit_status,svc_output = this.__executeAndRead("lssrc -S -s %s | awk ' NR > 1 '" % (svc_name))
         if exit_status != 0:
            this.__errExit(exit_status, svc_output)
         if len(svc_output) > 0:
            svc_attr_list = svc_output[0].strip('\n').split(':')
            svc_section.add(Property("Command Arguments", svc_attr_list[2]))
            svc_section.add(Property("Path", svc_attr_list[3]))
            svc_section.add(Property("UID", svc_attr_list[4]))
            svc_section.add(Property("AuditID", svc_attr_list[5]))
            svc_section.add(Property("Std. Input", svc_attr_list[6]))
            svc_section.add(Property("Std. Output", svc_attr_list[7]))
            svc_section.add(Property("Std. Error", svc_attr_list[8]))
            svc_section.add(Property("Action", svc_attr_list[9]))
            svc_section.add(Property("Multi", svc_attr_list[10]))
            svc_section.add(Property("Contact", svc_attr_list[11]))
            svc_section.add(Property("SvrKey", svc_attr_list[12]))
            svc_section.add(Property("SvrmType", svc_attr_list[13]))
            svc_section.add(Property("Priority", svc_attr_list[14]))
            svc_section.add(Property("SigNorm", svc_attr_list[15]))
            svc_section.add(Property("SigForce", svc_attr_list[16]))
            svc_section.add(Property("Display", svc_attr_list[17]))
            svc_section.add(Property("WaitTime", svc_attr_list[18]))
            svc_section.add(Property("GroupName", svc_attr_list[19]))
         svcs_root.add(svc_section)
      
      out_file = open(this.file_name, "w+")
      out_file.write(str(svcs_root))
      out_file.flush()
      out_file.close()
      
      return svcs_root
      
   def __getOSLevelAndPrtConf(this,root_section):
      summary_section = Section("System Summary")
      root_section.add(summary_section)

      summary_section.add(this.__getOSLevel())
      
      exit_status, output = this.__executeAndRead('prtconf')
      if exit_status != 0:
         this.__errExit(exit_status, output)

      if len(output) != 0:
         output_iter = output.__iter__()
         line = output_iter.next()
         while line != ' \n':
            (property_name, value) = line.split(': ')
            summary_section.add(Property(property_name,value.strip('\n')))
            line = output_iter.next()
         while line[:7] != 'Network':
            line = output_iter.next()
         line = output_iter.next()
         network_section = Section('Network Information')
         root_section.add(network_section)
         while line != ' \n':
            (property_name, value) = line.split(': ')
            network_section.add(Property(property_name.lstrip(),value.strip('\n')))
            line = output_iter.next()
         while line[:6] != 'Paging':
            line = output_iter.next()
         line = output_iter.next()
         paging_section = Section("Paging Space Information")
         root_section.add(paging_section)
         while line != ' \n':
            (property_name, value) = line.split(': ')
            paging_section.add(Property(property_name.lstrip(),value.strip('\n')))
            line = output_iter.next()
            
      return
      
   def __getJavaVersions(this, root_section):
      if os.environ.has_key('JAVA_HOME'):
         exit_status, output = this.__executeAndRead(os.environ['JAVA_HOME'] + '/bin/java -version 2>&1')
      else:
         exit_status, output = this.__executeAndRead('java -version 2>&1')

      if exit_status != 0:
         this.__errExit(exit_status, output)

      java_section = Section("Java")
      root_section.add(java_section)
      if len(output) >= 7:
         java_section.add(Property("Service Release",output[1].strip('\n')))
         java_section.add(Property("Virtual Machine",output[2].strip('\n')))
         for x in range(3,7):
            property_name, property_value = output[x].split('-')
            java_section.add(Property(property_name.rstrip(), property_value.strip(' \n')))
      return
           

   def __getDiskInformation(this,root_section):
      exit_status, mount_output = this.__executeAndRead("mount | awk ' NR > 2 { print $1\"^Mountpoint: \"$2,\",FileSystem: \"$3,\",Options: \"$7 }'")
      if exit_status != 0:
         this.__errExit(exit_status, mount_output)

      partition_section = Section("Disk Partitions")
      root_section.add(partition_section)
      for line in mount_output:
         (property_name, property_value) = line.split('^')
         partition_section.add(Property(property_name,property_value.strip('\n')))

      exit_status, df_output = this.__executeAndRead("df -g | awk ' NR > 1 { print $7\"^Partition: \"$1,\",Size: \"$2,\"Gb ,Avail: \",$3,\"Gb ,Used: \"$4,\",Inodes: \"$6 }'")
      if exit_status != 0:
         this.__errExit(exit_status, df_output)

      usage_section = Section("Disk Space Usage")
      root_section.add(usage_section)
      for line in df_output:
         (property_name, property_value) = line.split('^')
         usage_section.add(Property(property_name,property_value.strip('\n')))
      return

   def __getOSLevel(this):
      exit_status, output = this.__executeAndRead('oslevel -s')
      if exit_status != 0:
         this.__errExit(exit_status, output)

      return Property("OS Level", output[0].strip('\n'))

   def __printLines(this, lines):
      output = ""
      for line in lines:
          output += line
      return output
      
   def __errExit(this, exit_status, output):
      sys.stderr.write("Command execution failed. \nOutput produced:\n" + this.__printLines(output))
      sys.exit(exit_status)
      
   def __executeAndRead(this, command):
      processCommand = ProcessCommand(command)
      processCommand.run()
      return processCommand.getOutputAndExit()

