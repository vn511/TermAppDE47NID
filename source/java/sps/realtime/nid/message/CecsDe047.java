/**
 * This file contains proprietary information of Strategic Payments Services 
 * Pty Limited. Copying or reproduction without prior written approval is 
 * prohibited.
 *
 * Copyright (c) 2006-2014, Strategic Payments Services Pty Limited, NSW AUSTRALIA
 * All rights reserved.
 *
 * @author  : spsec122
 * @version : 1.0, 14/07/2014
 * 
 */

package sps.realtime.nid.message;

import java.util.HashSet;

import postilion.realtime.sdk.message.bitmap.PosEntryMode;
import postilion.realtime.sdk.message.bitmap.Iso8583Post.CardVerificationResult;
import postilion.realtime.sdk.message.bitmap.PosEntryMode.PanEntryMode;
import sps.realtime.nid.message.AdditionalDataNational;


public class CecsDe047 extends AdditionalDataNational 
{
	/**
	 * 
	 */
	private static final long serialVersionUID = 1L;

//	protected boolean isBinaryTag(String tag_name)
//	{
//		return false;
//	}

	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all missing tags in AdditionalDataNational
	 * (reference AS2805.2-2007)
	 */
	/*----------------------------------------------------------------------*/
	public static class As2805Tags extends Tags
	{
		public static final String DISHONOUR_CHEQUE_DETAILS							= "DIS";
		public static final String CARDHOLDER_AUTHENTICATION_VERIFICATION_RESULT	= "CAR";
		public static final String VERIFIED_ENROLMENT_RESPONSE						= "VER";
		public static final String PAYER_AUTHENTICATION_RESPONSE_STATUS				= "PAR"; 		
		public static final String DEPOSIT_TYPE										= "DEP";
		public static final String EFTPOS_FEE_CODE									= "EFC";
		/* Added this following to support Scheme Traffic - THESE ARE NOT AS2805 defined Tags */
		public static final String ELECTRONIC_OR_MOBILE								= "EOM";
		public static final String MERCHANT_STATE									= "MST";
		public static final String MERCHANT_STREET_ADDRESS							= "MSA";
		public static final String PAYMENT_FACILITATOR_ID							= "PFI";
		public static final String SUB_MERCHANT_ID									= "SMI";
		public static final String INDPENDENT_SALES_ORGANIZATION_ID					= "ISI";
		/* AS2805.2 2019 */
		public static final String ELECTRONIC_FEE_CODE								= "EFC"; /* Same as EFTPOS_FEE_CODE, left EFTPOS_FEE_CODE for backward compatibility */		
		public static final String TRANSACTION_ACCEPTANCE_METHOD					= "TAM";
		public static final String PRIMARY_FACTOR_VERIFICATION						= "PFV";
		public static final String SECONDARY_FACTOR_VERIFICATION					= "SFV";
		public static final String VALUE_ADDED_SERVICES_DATA						= "VAS";
		public static final String FORMAT_OF_CARD_ACCEPTOR_NAME_LOCATION			= "FCA";
		public static final String WALLET_INDICATOR									= "WLT";
		public static final String MERCHANT_CHOICE_ROUTING							= "MCR";
		public static final String DEFERRED_CARD_PRESENT							= "DCP";
		public static final String ACCOUNT_REFERENCE_INDICATOR						= "ARI";
		/* eftpos 20.02.01 */
		public static final String BUSINESS_APPLICATION_INDICATOR					= "BAI"; /* eftpos specific */
		/* April_2022 Compliance_Release*/
		public static final String _FRAUD_SCORE										= "FSC"; /* eftpos specific */ 
		public static final String _FRAUD_SUB_CLASSIFICATION_CODE					= "FCC"; /* eftpos specific */ 

		
	}		

	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the possible CCV result values
	 */
	/*----------------------------------------------------------------------*/
	public static class CardCheckValueResult extends CardVerificationResult
	{
		public static final String _M_MATCHED										= CardVerificationResult._M_CVV2_VALID_MATCH;
		public static final String _N_NOT_MATCHED									= CardVerificationResult._N_CVV2_INVALID_NON_MATCH;
		public static final String _P_NOT_PROCESSED									= CardVerificationResult._P_UNABLE_TO_PROCESS_CVV2;
		public static final String _S_SUSPICIOUS									= "S";
	}
	
	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the possible CAR result values
	 */
	/*----------------------------------------------------------------------*/
	public static class CardHolderAuthenticationVerificationResult
	{
		public static final String _BLANK_CAV_NOT_VALIDATED								= " ";
		public static final String _0_CAV_NOT_VALIDATED_DATA_ERROR						= "0";
		public static final String _1_CAV_FAILED_VALIDATION								= "1";
		public static final String _2_CAV_PASSED_VALIDATION								= "2";
		public static final String _3_CAV_VALIDATION_NOT_PERFORMED_AUTH_NOT_COMPLETED	= "3";
		public static final String _4_CAV_VALIDATION_NOT_PERFORMED_SYS_ERROR			= "4";
		public static final String _5_CAV_NOT_VALIDATED_NOT_PARTICIPANT					= "5";
		public static final String _6_CAV_NOT_VALIDATED_NOT_SET_TO_PARTICIPATE			= "6";
	}
	
	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the possible VAR
	 */
	/*----------------------------------------------------------------------*/
	public static class VerifiedEnrolmentResponse
	{
		public static final String _U_UNABLE_TO_VERIFY_ENROLMENT						= "U";
		public static final String _N_CARDHOLDER_NOT_ENROLLED							= "N";
		public static final String _Y_CARDHOLDER_IS_ENROLLED							= "Y";
	}	
	
	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the possible PAR
	 */
	/*----------------------------------------------------------------------*/
	public static class PayerAuthenticationResponseStatus
	{
		public static final String _U_ACS_UNAVAILABLE						= "U";
		public static final String _A_CARDHOLDER_NOT_ENROLLED_BUT_ATTEMPTED	= "A";
		public static final String _N_AUTHENTICATION_FAILED					= "N";
		public static final String _Y_AUTHENTICATION_SUCCESSFUL				= "Y";
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the possible ECM
	 */
	/*----------------------------------------------------------------------*/
	public static class EcmMethod
	{
		public static final String _0_UNKNOWN_OR_NOT_APPLICABLE				= "0";
		public static final String _1_TELEPHONE_ORDER						= "1";
		public static final String _2_MAIL_ORDER							= "2";
		public static final String _3_INTERNET_ORDER						= "3";
		/* April 2021 eftpos Mandate */
		public static final String _4_FIRST_USE_OF_PAN						= "4";
		
	}
	public static class EcmType
	{
		public static final String _0_UNKNOWN_OR_NOT_APPLICABLE				= "0";
		public static final String _1_SINGLE_TRANSACTION					= "1";
		public static final String _2_RECURRING_TRANSACTION					= "2";
		public static final String _3_INSTALMENT_PAYMENT					= "3";
	}

	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the possible SLI as per AS2805.2 2019
	 */
	/*----------------------------------------------------------------------*/
	public static class SecurityLevelIndicator
	{
		public static final String _00_NOT_APPLICABLE																				= "00";
		public static final String _05_AUTHENTICATED_SECURE_ELECTRONIC_COMMERCE_TRANSACTION											= "05";
		public static final String _06_NON_AUTHENTICATED_SERCURE_ELECTRONIC_COMMERCE_TRANSACTION_CARD_ACCEPTOR_CERTIFIED			= "06";
		public static final String _07_NON_AUTHENTICATED_SERCURE_ELECTRONIC_COMMERCE_TRANSACTION_AUTHENTICATION_CANNOT_BE_PERFORMED	= "07";
		public static final String _08_NON_SECURE_TRANSACTION_CLEAR_OPEN_NETWORK													= "08";
		public static final String _10_ONLINE_WALLET_ISSUER_RISK																	= "10";
		public static final String _11_ONLINE_WALLET_MERCHANT_RISK																	= "11";
	}
	/* eftpos 20.02.01 */
	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains all the possible BAI values
	 */
	/*----------------------------------------------------------------------*/
	public static class BusinessApplicationIndicator
	{
		public static final String _BB_BUSINESS_TO_BUSINESS				= "BB";
		public static final String _BD_BANK_DEPOSIT						= "BD";
		public static final String _CD_CHARITY_DEPOSIT					= "CD";
		public static final String _FD_FUNDS_DISBURSEMENT				= "FD";
		public static final String _GD_GOVERNMENT_DISBURSEMENT			= "GD";
		public static final String _LD_LOAN_DISBURSEMENT				= "LD";
		public static final String _LR_LOAN_REPAYMENT					= "LR";
		public static final String _LO_LOYALTY_AND_OFFERS				= "LO";
		public static final String _MI_MERCHANT_REPAYMENT				= "MI";
		public static final String _OG_ONLINE_GAMBLING_PAYOUT			= "OG";
		public static final String _PD_PAYROLL_DISBURSEMENT				= "PD";
		public static final String _PP_PERSON_TO_PERSON					= "PP";
		public static final String _WF_WALLET_FUNDING					= "WF";
		public static final String _WR_WITHDRAWAL_REVOKE				= "WR";
	}
	
	/*----------------------------------------------------------------------*/
	/**
	 * This static class contains some fixed FCA values
	 */
	/*----------------------------------------------------------------------*/
	public static class FormatCardAcceptorNameLocation
	{
		public static final String _00_UNKNOWN							= "00";
		public static final String _01_AS2805							= "01";
		public static final String _02_EDAF								= "02";
	}

	/*----------------------------------------------------------------------*/
	// Static variables
	/*----------------------------------------------------------------------*/
	private static HashSet<String>	hsSupportedTags;



	/*----------------------------------------------------------------------*/
	// Static initialisation
	/*----------------------------------------------------------------------*/
	static
	{
		hsSupportedTags = new HashSet<String>();
		hsSupportedTags.add(As2805Tags._3D_SECURE_CAVV);
		hsSupportedTags.add(As2805Tags._3D_SECURE_XID);
		hsSupportedTags.add(As2805Tags.ECOM_MOTO_INDICATOR);
		hsSupportedTags.add(As2805Tags.FALLBACK_INDICATOR);
		hsSupportedTags.add(As2805Tags.SECURITY_LEVEL_INDICATOR);
		hsSupportedTags.add(As2805Tags.PAYER_AUTHENTICATION_RESPONSE_STATUS);
		hsSupportedTags.add(As2805Tags.VERIFIED_ENROLMENT_RESPONSE);
		hsSupportedTags.add(As2805Tags.CARDHOLDER_AUTHENTICATION_VERIFICATION_RESULT);
	}
}
