/**
 * This file contains proprietary information of Strategic Payments Services Pty
 * Limited. Copying or reproduction without prior written approval is
 * prohibited.
 * 
 * Copyright (c) 2006-2014, Strategic Payments Services Pty Limited, NSW
 * AUSTRALIA All rights reserved.
 * 
 * @author : ltan
 * @version : 1.0, 13/02/2024
 * 
 */
package sps.realtime.nid;


import java.util.HashMap;
import java.util.Map;

import postilion.realtime.sdk.message.bitmap.Iso8583;
import postilion.realtime.sdk.message.bitmap.Iso8583.MsgType;
import postilion.realtime.sdk.message.bitmap.Iso8583Post;
import postilion.realtime.sdk.message.bitmap.StructuredData;
import postilion.realtime.sdk.node.AIntegrationDriver;
import postilion.realtime.sdk.node.AIntegrationDriverEnvironment;
import postilion.realtime.sdk.node.Action;
import sps.realtime.nid.message.CecsDe047;
import sps.realtime.nid.cache.DE47TLICacheDAO;
import sps.realtime.nid.message.AdditionalDataNational;


public class TermAppDE47NID extends AIntegrationDriver
{

	/*----------------------------------------------------------------------*/
	/*Parameter : 
	 * (non-Javadoc)
	 * 
	 * @see
	 * postilion.realtime.sdk.node.AIntegrationDriver#init(postilion.realtime
	 * .sdk.node.AIntegrationDriverEnvironment, java.lang.String,
	 * java.lang.String)
	 */
	/*----------------------------------------------------------------------*/
	@Override
	public void init(AIntegrationDriverEnvironment nodeApplication,
					 String integrationDriverParameters, 
					 String customClassParameters) throws Exception
	{
		// No init needed for now.
		super.init(nodeApplication, integrationDriverParameters, customClassParameters);
		if(integrationDriverParameters != null)
		{
			loadParticipantMaps(integrationDriverParameters);
		}
	}
	
	

	/*----------------------------------------------------------------------*/
	/*
	 * (non-Javadoc)
	 * 
	 * @seepostilion.realtime.sdk.node.AIntegrationDriver# processMsgFromRemote
	 * (postilion.realtime.sdk.node.AIntegrationDriverEnvironment,
	 * postilion.realtime.sdk.message.bitmap.Iso8583Post)
	 */
	/*----------------------------------------------------------------------*/

	@Override
	public void processResyncCommand(AIntegrationDriverEnvironment nodeApplication,
									 String integrationDriverParameters, 
									 String customClassParameters) throws Exception
	{
		super.processResyncCommand(nodeApplication, integrationDriverParameters, customClassParameters);
		if (integrationDriverParameters != null) {
			loadParticipantMaps(integrationDriverParameters);
		}
	}
	 

	/* (non-Javadoc)
	 * @see postilion.realtime.sdk.node.AIntegrationDriver#processMsgFromRemote(postilion.realtime.sdk.node.AIntegrationDriverEnvironment, postilion.realtime.sdk.message.bitmap.Iso8583Post)
	 */
	@Override
	public Action processMsgFromRemote(AIntegrationDriverEnvironment nodeApplication, 
									   Iso8583Post msg) throws Exception
	{
				
		
		StructuredData structuredData = ((Iso8583Post)msg).getStructuredData();
		if (structuredData != null)
		{
			String oriDE47 = structuredData.get(OriDE47);
			if (oriDE47 != null) {
				
				CecsDe047 de047 = new CecsDe047();
								
				de047.fromMessage(oriDE47);
				
				String data = de047.toMessage();
				

				AdditionalDataNational additionalDataNational = new AdditionalDataNational();
				String structMessage = structuredData.get(STRUCT_ADDITIONAL_DATA_NATIONAL_KEY);
				if (structMessage != null)
				{
					additionalDataNational.fromMessage(structMessage);
					structuredData.put(STRUCT_ADDITIONAL_DATA_NATIONAL_KEY, additionalDataNational.toMessage() + data);
				}
				else
				{
					structuredData.put(STRUCT_ADDITIONAL_DATA_NATIONAL_KEY, data);
				}
				
				/*To support DE 47 MRC (Message Reason Code) tag: to populate Transaction Manager Field 127.22 (Structured Data)tag �MessageReasonCode�*/
				/*JIRA ID: ACQ-8246 */
				
				if (de047.containsKey(CecsDe047.As2805Tags.MESSAGE_REASON_CODE) == true)
				{		
					structuredData.put(MESSAGE_REASON_CODE, de047.get(CecsDe047.As2805Tags.MESSAGE_REASON_CODE));						
				}
				
				/*To support DE 47 TLID (Transaction Link Identifier) tag: to populate Transaction Manager Field 127.22 (Structured Data)tag TLID*/
				/*JIRA ID: ACQ-9108 */
				
				if (de047.containsKey(CecsDe047.As2805Tags.TRANSACTION_LINK_IDENTIFIER) == true)
				{		
					structuredData.put(TRANSACTION_LINK_IDENTIFIER, de047.get(CecsDe047.As2805Tags.TRANSACTION_LINK_IDENTIFIER));						
				}
				
				msg.putStructuredData(structuredData);
			}
			
		}
		
		
		return new Action(msg, null, null, null);
	}
	
	
	
	/**
	 * Method to modify/add response element before sending message to Terminal
	 * Added logic to 
	 * @AIntegrationDriverEnvironment nodeApplication
	 * @Iso8583Post msg
	 */
	@Override
	public Action processMessageFromTranmgrSourceNode(
			AIntegrationDriverEnvironment nodeApplication, Iso8583Post msg)
			throws Exception {
		
		if(MsgType.isResponse(msg.getMsgType()) && 
				( msg.getMsgType() == MsgType._0210_TRAN_REQ_RSP || 
				msg.getMsgType() == MsgType._0110_AUTH_REQ_RSP))
		{
			String participant_name = msg.getPrivField(Iso8583Post.PrivBit._012_TERMINAL_OWNER);
			String participant = null;
			if(participant_map != null)
			{
				participant = participant_map.get(participant_name);
			}
			
			//Structured data Tag TLID - indicates it is Mastercard generated TLID 
			//TLID value is present in 127.022 structure data, if available pass it
			//Participating client in Structure Data "SPS_CNI_DE47_ADDITIONAL_DATA_NATIONAL_RSP" element.
			//if the relevant flag is enabled
			StructuredData structured_data = msg.getStructuredData();
			if(structured_data != null && structured_data.get(TRANSACTION_LINK_IDENTIFIER) != null)
			{
				String tliValue = structured_data.get(TRANSACTION_LINK_IDENTIFIER);
				if(participant_tlidflag.containsKey(participant) && 
						participant_tlidflag.get(participant).equalsIgnoreCase("Y"))
				{
					CecsDe047 de047 = new CecsDe047();
					de047.put(TRANSACTION_LINK_IDENTIFIER_RSP, tliValue);
					structured_data.put(STRUCT_ADDITIONAL_DATA_NATIONAL_RESP_KEY, de047.toMessage());
					msg.putStructuredData(structured_data);
				}
			}
		}
		

		return new Action(null, msg, null, null);		
	}	
	
	private void loadParticipantMaps(String integrationDriverParameters) throws Exception {
		de47TLICacheDao = new DE47TLICacheDAO();
        String[] params = integrationDriverParameters.split(";");

        for (String param : params) {
            String[] pairs = param.split(",");
            String participantId = null;
            String tlide47Value = null;

            for (String pair : pairs) {
                String[] keyValue = pair.split("=");
                if (keyValue.length == 2) {
                    if ("participan_id".equals(keyValue[0])) {
                        participantId = keyValue[1];
                    } else if ("TLIDE47".equals(keyValue[0])) {
                    	tlide47Value = keyValue[1];
                    }
                }
            }

            // Only add to map if both keys are present
            if (participantId != null && tlide47Value != null) {
            	participant_tlidflag.put(participantId, tlide47Value);
            }
        }
        
        HashMap<String, String> participant_map_db = de47TLICacheDao.getAllParticipant();
		if(participant_map_db != null)
		 {
			participant_map = participant_map_db;
		 }
		 de47TLICacheDao.disconnect();
	}
	
	

	/*----------------------------------------------------------------------
	 * VARIABLES
	 *----------------------------------------------------------------------*/  	
     // Map to store participan_id -> TLIDE47
	private Map<String, String> participant_tlidflag = new HashMap<String, String>();
    private HashMap<String, String> participant_map = new HashMap<String, String>();
    private DE47TLICacheDAO de47TLICacheDao;
	private static final String	STRUCT_ADDITIONAL_DATA_NATIONAL_KEY	= "SPS_CNI_DE47_ADDITIONAL_DATA_NATIONAL";
	private static final String	STRUCT_ADDITIONAL_DATA_NATIONAL_RESP_KEY	= "SPS_CNI_DE47_ADDITIONAL_DATA_NATIONAL_RSP";
	private static final String OriDE47= "OriginalDE47TermAppSPS";
	private static final String	MESSAGE_REASON_CODE	="MessageReasonCode";	
	private static final String	TRANSACTION_LINK_IDENTIFIER	="TLID";
	private static final String	TRANSACTION_LINK_IDENTIFIER_RSP	="TLI";



//	private static final String DE_0100_Value = "57994410557";
	
	
}