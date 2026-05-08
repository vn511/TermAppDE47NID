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
from tempfile import NamedTemporaryFile

class Collector:
   """DB2 Collector"""
   
   def __init__(this):
      this.user_name = None
      this.pass_word = None

   def collect(this, root_section):
      db2_root_section = root_section
      # get filename off the input pipe
      this.file_name = raw_input()
      # get username / password off the input pipe
      this.user_name = raw_input()
      this.pass_word = raw_input()
      this.__getDBMConfig(db2_root_section)
      this.__getDBConfigRealtime(db2_root_section)
      this.__getTablespacesRealtime(db2_root_section)
      this.__getLogSpaceStats(db2_root_section)
      this.__getTableSpaceStats(db2_root_section)
      
      out_file = open(this.file_name, "w+")
      out_file.write(str(db2_root_section))
      out_file.flush()
      out_file.close()
      
      return db2_root_section

   def __doDB2Command(this, command, ignore_status=False):
      this.__executeAndRead("db2 connect to REALTIME user '" + this.user_name + "' using '" + this.pass_word + "'")
      this.__executeAndRead("db2 set schema REALTIME")
      this.__executeAndRead("db2 set path SYSFUN,SYSPROC,REALTIME")
      exit_status, output = this.__executeAndRead("db2 " + command)
      if not ignore_status and exit_status != 0:
         print "Failed while doing: ", command
         this.__errExit(exit_status, output)
      this.__executeAndRead("db2 commit")
      this.__executeAndRead("db2 terminate")
      return output

   def __getDBMConfig(this,root_section):
      dbm_section = Section("Database Manager Config")
      root_section.add(dbm_section)
      
      output = this.__doDB2Command("get dbm config")
      if len(output) > 0:
         prefix = ""
         for line in output:
            property = line.split('=',1)
            if len(property) == 2:
               dbm_section.add(Property(prefix + property[0].strip(' \n'), property[1].strip(' \n')))
            else:
               name = property[0].strip(' \n')
               if (name[:7] == 'Default'):
                  prefix = name + ": "
               else:
                  prefix = ""

      return

   def __getDBConfigRealtime(this,root_section):
      rtdb_section = Section("Realtime Database Config")
      root_section.add(rtdb_section)

      output = this.__doDB2Command("get db config for REALTIME")
      cur_section = rtdb_section
      if len(output) > 0:
         for line in output:
            property = line.split('=',1)
            if len(property) == 2:
               cur_section.add(Property(property[0].strip(' \n'), property[1].strip(' \n')))
            else:
               pass 

      return

   def __getTablespacesRealtime(this,root_section):
      rtts_section = Section("Realtime Tablespaces")
      root_section.add(rtts_section)

      output = this.__doDB2Command("list tablespaces show detail")
      cur_section = rtts_section
      if len(output) > 0:
         for line in output:
            property = line.split('=',1)
            if len(property) == 2:
               cur_section.add(Property(property[0].strip(' \n'), property[1].strip(' \n')))
            else:
               pass # Although there is data

      return

   def __getLogSpaceStats(this,root_section):
      lss_section = Section("Log Space Statistics")
      root_section.add(lss_section)

      this.__doDB2Command("drop view 'DB2$MON_DB'",True)

      mytempfile = NamedTemporaryFile()
      mytempfile.write("""\
create view DB2$MON_DB as select * from table(snapshot_database('',-1)) as sntable!
select int(total_log_used/1024/1024) as "Log Used (Meg)", int(total_log_available/1024/1024) as "Log Space Free (Meg)", int((float(total_log_used) / float(total_log_used+total_log_available))*100) as "Pct Used", int(tot_log_used_top/1024/1024) as "Max Log Used (Meg)", int(sec_log_used_top/1024/1024) as "Max Sec. Used (Meg)", int(sec_logs_allocated) as "Secondaries" from DB2$MON_DB!
""")
      mytempfile.flush()
      name = mytempfile.name
      output = this.__doDB2Command("-td! -f %s" % name)
      mytempfile.close()
      if len(output) > 0:
         next_line_is_it = False
         for line in output:
            if line[:3] == '---':
               next_line_is_it = True
               continue
            if next_line_is_it:
               items = line.strip('\n').split()
               lss_section.add(Property("Log Used(Mb)",items[0]))
               lss_section.add(Property("Log Avail(Mb)",items[1]))
               lss_section.add(Property("Log Used(%)",items[2]))
               lss_section.add(Property("Max Log Used(Mb)",items[3]))
               lss_section.add(Property("Max Secondaries Used(Mb)",items[4]))
               lss_section.add(Property("Secondaries",items[5]))
               break

      return

   def __getTableSpaceStats(this,root_section):
      tss_section = Section("Tablespace Statistics")
      root_section.add(tss_section)

      this.__doDB2Command("drop view 'DB2$MON_TBS_CFG'",True)
      
      mytempfile = NamedTemporaryFile()
      mytempfile.write("""\
create view DB2$MON_TBS_CFG as select * from table(snapshot_tbs_cfg('',-1)) as sntable!
select  substr(tablespace_name,1,30) as "Tablespace Name",
case (tablespace_type)
when 0 then 'DMS'
else 'SMS'
end as "Type",
case (tablespace_state)
when 0 then 'Normal'
else 'Other ' || CAST(char(tablespace_state) as VARCHAR(20))
end as "State",
CAST(CHAR(page_size) AS VARCHAR(5)) as "Page Size",
case (free_pages)
when 0 then 100
else smallint((float(free_pages) / float(total_pages))*100)
end as "% Free Space",
int((free_pages*page_size) / 1024 / 1024) as "Meg Free Space"
from DB2$MON_TBS_CFG!
""")
      mytempfile.flush()
      name = mytempfile.name
      output = this.__doDB2Command("-td! -f %s" % name)
      mytempfile.close()

      if len(output) > 0:
         can_process_lines = False
         for line in output:
            if line[:3] == '---':
               can_process_lines = True
               continue
            if can_process_lines:
               items = line.strip('\n').split()
               if len(items) < 6:
                  break
               tss_section.add(Property("TableSpace",items[0]))
               tss_section.add(Property("Type",items[1]))
               tss_section.add(Property("State",items[2]))
               tss_section.add(Property("Page Size",items[3]))
               tss_section.add(Property("Free Space",items[5] + " Mb (" + items[4] + "%)"))
      return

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
         
if __name__ == '__main__':
   db2 = Collector()
   print db2.collect(Section("ROOT"))

