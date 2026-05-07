/**
 * This file contains proprietary information of Strategic Payments Services Pty
 * Limited. Copying or reproduction without prior written approval is
 * prohibited.
 * 
 * Copyright (c) 2006-2009, Strategic Payments Services Pty Limited, NSW
 * AUSTRALIA All rights reserved.
 * 
 * @author : Pooja Sainani
 * @version : 1.0, 03/08/2011
 * 
 */
package sps.realtime.nid.message;



import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;

import postilion.realtime.sdk.message.bitmap.XHashtableMessageDataInconsistent;
import postilion.realtime.sdk.util.AnsOutputStream;
import postilion.realtime.sdk.util.XPostilion;
import postilion.realtime.sdk.util.convert.AmountFormat;
import postilion.realtime.sdk.xml.XmlObjectFactory;
import sps.realtime.nid.message.additionalData.xml.*;

/*----------------------------------------------------------------------*/
/**
 * This class is used to pack and unpack Additional Data, National (field 47)
 */
/*----------------------------------------------------------------------*/
public class AdditionalDataNational extends HashMap<String, String>
{
	/**
	 * 
	 */
	private static final long	serialVersionUID	= 1L;

	/*----------------------------------------------------------------------*/
	/**
	 * This method will unpack field 47 from the AAAxxxx\BBByyyy\ format
	 * 
	 * @param raw_msg
	 *            the string value as found in Additional Data, National(field
	 *            47)
	 * @throws XPostilion
	 */
	/*----------------------------------------------------------------------*/
	public void fromMessage(String raw_msg) throws XPostilion
	{
		this.clear();

		if (raw_msg != null)
		{
			int length = raw_msg.length();
			int[] offset = new int[]
			{ 0 };

			while (offset[0] < length)
			{
				String tag = unpackTag(raw_msg, offset);
				String value = unpackValue(raw_msg, offset);

				if (Tags.LENGTH_INDICATOR.equals(tag))
				{
					int value_len = Integer.parseInt(value);
					tag = unpackTag(raw_msg, offset);
					value = unpackBinaryValue(raw_msg, offset, value_len);
				}

				put(tag, value);
			}
		}
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This method will pack field 47 to the AAAxxxx\BBByyyy\ format
	 * 
	 * @return the string value to be placed in Additional Data, National(field
	 *         47)
	 * @throws XPostilion
	 */
	/*----------------------------------------------------------------------*/
	public String toMessage()
	{
		if (this.size() == 0)
		{
			return null;
		}

		StringBuffer buffer = new StringBuffer();
		for (Map.Entry<String, String> entry : this.entrySet())
		{
			if (isBinaryTag(entry.getKey()))
			{
				buffer.append(Tags.LENGTH_INDICATOR);
				buffer.append(AmountFormat.toString(entry.getValue().length(),
						3));
				buffer.append(FS);
			}
			buffer.append(entry.getKey());
			buffer.append(entry.getValue());

			buffer.append(FS);
		}

		return buffer.toString();
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This method will display the contents of the hashtable
	 */
	/*----------------------------------------------------------------------*/
	public synchronized String toString()
	{
		if (this.size() == 0)
		{
			return null;
		}

		StringBuffer buffer = new StringBuffer();
		for (Map.Entry<String, String> entry : this.entrySet())
		{
			buffer.append(entry.getKey());
			buffer.append('=');
			buffer.append(entry.getValue());
			buffer.append('\n');
		}

		return buffer.toString();
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This method will pack the data to XML format
	 */
	/*----------------------------------------------------------------------*/
	public String toXml() throws Exception
	{
		boolean empty = true;

		ObjectFactory factory = new ObjectFactory();

		sps.realtime.nid.message.additionalData.xml.AdditionalDataNational xml_data = factory
				.createAdditionalDataNational();

		for (Map.Entry<String, String> entry : this.entrySet())
		{
			 if (!excludeTagFromXml(entry.getKey()))
			 {
				empty = false;
				Tag tag = factory.createTag();
				tag.setName(entry.getKey());
				tag.setValue(entry.getValue());
	
				xml_data.getTag().add(tag);
			 }
		}

		if (!empty)
		{
			java.net.URL schema_url = XmlObjectFactory
					.getDefaultSchemaUrl(sps.realtime.nid.message.additionalData.xml.AdditionalDataNational.class);
			AnsOutputStream out = new AnsOutputStream(256);

			XmlObjectFactory.toXml(out, xml_data, schema_url);

			return out.toString();
		}

		return null;
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This method will unpack the data from XML format
	 */
	/*----------------------------------------------------------------------*/
	public void fromXml(String xml_string) throws Exception
	{
		this.clear();

		java.net.URL schema_url = XmlObjectFactory
				.getDefaultSchemaUrl(sps.realtime.nid.message.additionalData.xml.AdditionalDataNational.class);

		// Unmarshal the object
		sps.realtime.nid.message.additionalData.xml.AdditionalDataNational xml_data = (sps.realtime.nid.message.additionalData.xml.AdditionalDataNational) XmlObjectFactory
				.fromXml(sps.realtime.nid.message.additionalData.xml.AdditionalDataNational.class, xml_string, schema_url);

		for (Tag tag : xml_data.getTag())
		{
			this.put(tag.getName(), tag.getValue());
		}
	}

	/*----------------------------------------------------------------------*/
	// Utility methods
	/*----------------------------------------------------------------------*/

	/*----------------------------------------------------------------------*/
	/**
	 * This method will unpack the tag from the indicated offset in the string.
	 * 
	 * @param raw_msg
	 *            The String value received in Additional Data, National (field
	 *            47)
	 * @param offset
	 *            An array of integers containing a single int indicating the
	 *            current offset. This is sent as an array to allow the updating
	 *            of the offset
	 * @throws XPostilion
	 */
	/*----------------------------------------------------------------------*/
	protected String unpackTag(String raw_msg, int[] offset) throws XPostilion
	{
		if (offset[0] + 3 > raw_msg.length())
		{
			throw new XHashtableMessageDataInconsistent(raw_msg,
					"Could not unpack tag at offset " + offset[0]);
		}

		offset[0] = offset[0] + 3;
		return raw_msg.substring(offset[0] - 3, offset[0]);
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This method will unpack the value from the indicated offset in the
	 * string.
	 * 
	 * @param raw_msg
	 *            The String value received in Additional Data, National (field
	 *            47)
	 * @param offset
	 *            An array of integers containing a single int indicating the
	 *            current offset. This is sent as an array to allow the updating
	 *            of the offset
	 * @throws XPostilion
	 */
	/*----------------------------------------------------------------------*/
	protected String unpackValue(String raw_msg, int[] offset)
	{
		String value = "";
		int end = raw_msg.indexOf(FS, offset[0]);

		if (end < 0)
		{
			throw new XHashtableMessageDataInconsistent(raw_msg,
					"Could not unpack value at offset " + offset[0]);
		} else if (end > offset[0])
		{
			value = raw_msg.substring(offset[0], end);
		}

		offset[0] = end + 1;
		return value;
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This method will unpack the value from the indicated offset in the string
	 * for binary tags.
	 * 
	 * @param raw_msg
	 *            The String value received in Additional Data, National (field
	 *            47)
	 * @param offset
	 *            An array of integers containing a single int indicating the
	 *            current offset. This is sent as an array to allow the updating
	 *            of the offset
	 * @param length
	 *            The expected length of binary data
	 * @throws XPostilion
	 */
	/*----------------------------------------------------------------------*/
	protected String unpackBinaryValue(String raw_msg, int[] offset, int length)
	{
		String value = "";
		int end = offset[0] + length;

		if (end <= offset[0])
		{
			throw new XHashtableMessageDataInconsistent(raw_msg,
					"Could not unpack value at offset " + offset[0]);
		} else if (end > offset[0])
		{
			value = raw_msg.substring(offset[0], end);
		}

		offset[0] = end + 1;
		return value;
	}

	/*----------------------------------------------------------------------*/
	/**
	 * Indicates whether a specific tag should be excluded from the XML
	 * structure placed in structured data.
	 * 
	 * @param tag_name
	 *            The name of the tage
	 * @return true if the tag should be excluded from the XML
	 */
	/*----------------------------------------------------------------------*/
	protected boolean excludeTagFromXml(String tag_name)
	{
		return hs_excluded_tags.contains(tag_name);
	}

	/*----------------------------------------------------------------------*/
	/**
	 * Indicates whether a specific tag should is a binary tag (requires the
	 * length tag).
	 * 
	 * @param tag_name
	 *            The name of the tage
	 * @return true if the tag is a binary tag
	 */
	/*----------------------------------------------------------------------*/
	protected boolean isBinaryTag(String tag_name)
	{
		return hs_binary_tags.contains(tag_name);
	}

	/*----------------------------------------------------------------------*/
	// CONSTANTS
	/*----------------------------------------------------------------------*/
	protected static final char	FS	= '\\';

	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the expected tags
	 */
	/*----------------------------------------------------------------------*/
	public static class Tags
	{
		public static final String	FALLBACK_INDICATOR			= "FBK";
		public static final String	FAILED_CARD_READ			= "FCR";
		public static final String	TERM_CAPABILITY_CODE		= "TCC";
		public static final String	CHEQUE_DETAILS				= "CHQ";
		public static final String	CHEQUE_RESPONSE				= "CHR";
		public static final String	CARD_CHECK_VALUE			= "CCV";
		public static final String	CARD_CHECK_INDICATOR		= "CCI";
		public static final String	CARD_CHECK_TYPE				= "CCT";
		public static final String	ECOM_MOTO_INDICATOR			= "ECM";
		public static final String	SECURITY_LEVEL_INDICATOR	= "SLI";
		public static final String	LENGTH_INDICATOR			= "LEN";
		public static final String	_3D_SECURE_XID				= "XID";
		public static final String	_3D_SECURE_CAVV				= "CAV";
		public static final String	POST_CODE_CARD_ACCEPTOR		= "PCA";
		public static final String	POST_CODE_CARD_HOLDER		= "PCH";
		public static final String	MESSAGE_REASON_CODE			= "MRC";
		public static final String	TRANSACTION_LINK_IDENTIFIER	= "TLI";
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the fallback indicator values
	 */
	/*----------------------------------------------------------------------*/
	public static class FallbackIndicators
	{
		public static final String	_E_AUTO_GEN_BY_POS		= "E";
		public static final String	_V_MANUAL_GEN_ON_POS	= "V";
		public static final String	_A_MANUAL_BY_ACQUIRER	= "A";
		public static final String	_O_MERCHANT_OVERRIDE	= "O";
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the possible CCV result values
	 */
	/*----------------------------------------------------------------------*/
	public static class CCVResults
	{
		public static final String	MATCHED			= "M";
		public static final String	NOT_MATCHED		= "N";
		public static final String	NOT_PROCESSED	= "P";
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the possible e-commerce moto indicator
	 * values
	 */
	/*----------------------------------------------------------------------*/
	public static class EComMotoIndicator
	{
		public static final String	METHOD_UNKNOWN		= "0";
		public static final String	METHOD_TELEPHONE	= "1";
		public static final String	METHOD_MAIL			= "2";
		public static final String	METHOD_INTERNET		= "3";

		public static final String	TYPE_UNKNOWN		= "0";
		public static final String	TYPE_SINGLE			= "1";
		public static final String	TYPE_RECURRING		= "2";
		public static final String	TYPE_INSTALMENT		= "3";
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the security level indicator values
	 */
	/*----------------------------------------------------------------------*/
	public static class SecurityLevelIndicator
	{
		public static final String	NOT_APPLICABLE						= "00";
		public static final String	SECURE_WITH_CA_AND_CH_CERTS			= "05";
		public static final String	NON_AUTH_SECURE_WITH_CA_SET_CERTS	= "06";
		public static final String	NON_AUTH_SECURE_WITHOUTCA_SET_CERTS	= "07";
		public static final String	NON_SECURE_OPEN_NETWORK				= "08";
		public static final String	NON_AUTH_SECURE_WITH_CA_OTHER_CERTS	= "09";
	}
	
	public static class FunctionCode
	{
		public static final String	_0200_EFB_VOICE_AUTH_ELEC			= "200";
		public static final String	_0201_EFB_UNDER_OFFLINE_LIMITS_ELEC	= "201";
		public static final String	_0210_EFB_VOICE_AUTH_IMPRINT		= "210";
		public static final String	_0211_EFB_NO_AUTH_IMPRINT			= "211";
	}

	/*----------------------------------------------------------------------*/
	// Static variables
	/*----------------------------------------------------------------------*/
	private static HashSet<String>	hs_excluded_tags;
	private static HashSet<String>	hs_binary_tags;

	/*----------------------------------------------------------------------*/
	// Static initialization
	/*----------------------------------------------------------------------*/
	static
	{
		hs_excluded_tags = new HashSet<String>();
		hs_excluded_tags.add(Tags._3D_SECURE_CAVV);
		hs_excluded_tags.add(Tags._3D_SECURE_XID);
		hs_excluded_tags.add(Tags.CARD_CHECK_VALUE);
		hs_excluded_tags.add(Tags.CHEQUE_DETAILS);

		hs_binary_tags = new HashSet<String>();
		hs_binary_tags.add(Tags._3D_SECURE_CAVV);
		hs_binary_tags.add(Tags._3D_SECURE_XID);
	}

	/*----------------------------------------------------------------------*/
	// USED FOR TESTING ONLY!
	/*----------------------------------------------------------------------*/
	public static void main(String[] args) throws Exception
	{
		// FBKE\XXX78787JHJHJ88\CCV12345\

		AdditionalDataNational msg = new AdditionalDataNational();
		// msg.fromMessage("FBKA\\FCR\\CCV123\\TCC00\\LEN020\\XID00007878780976643243");
		msg.fromMessage("FBKE\\CCV123\\XXX78787JHJHJ88\\");
		System.out.println(msg.toString());
		System.out.println(msg.toXml());
		// System.out.println(msg);
		// msg.put(Tags.FALLBACK_INDICATOR, "V");
		// msg.put(Tags.CARD_CHECK_VALUE, "999");
		// msg.put(Tags.TERM_CAPABILITY_CODE, "12");
		// //msg.remove(Tags.FAILED_CARD_READ);
		// System.out.println(msg.toMessage());
		// System.out.println(msg.toXml());
		//		
		// String xml =
		// "<?xml version=\"1.0\" encoding=\"UTF-8\"?> <AdditionalDataNational><Tag><Name>FBK</Name><Value>V</Value></Tag><Tag><Name>FCR</Name><Value></Value></Tag><Tag><Name>TCC</Name><Value>12</Value></Tag></AdditionalDataNational>";
		// msg = new AdditionalDataNational();
		// msg.fromXml(xml);
		// System.out.println(msg.toMessage());
		// System.out.println(msg.toXml());
	}
}
