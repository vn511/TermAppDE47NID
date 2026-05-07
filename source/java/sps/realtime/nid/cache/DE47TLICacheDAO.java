package sps.realtime.nid.cache;

import java.sql.CallableStatement;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.HashMap;

import postilion.realtime.sdk.jdbc.JdbcManager;


/*----------------------------------------------------------------------*/
public class DE47TLICacheDAO
{
	/*----------------------------------------------------------------------*/
	/**
	 * Initialise the database connection.
	 */
	/*----------------------------------------------------------------------*/
	public DE47TLICacheDAO() throws Exception
	{
		this.initialise();
	}

	
	
	/*----------------------------------------------------------------------*/
	/**
	 * @return Hashmap with participant name and participant id
	 * @throws Exception
	 */
	/*----------------------------------------------------------------------*/
	public HashMap<String, String> getAllParticipant() throws Exception
	{	
		HashMap<String, String> participant_map = null;
		ResultSet rs = get_all_participant_list();		
		if(rs !=  null)
		{
			participant_map = new HashMap<String, String>();
			while(rs.next())
			{				
				participant_map.put(rs.getString(2),rs.getString(1));
			}
		}
		return participant_map;
	}
	
	
	/*----------------------------------------------------------------------*/
	/**
	 * @return Resultset with all the participant name and participant id
	 * @throws Exception
	 */
	/*----------------------------------------------------------------------*/
	public ResultSet get_all_participant_list() throws Exception
	{		
		CallableStatement cni_sp_cs = connection.prepareCall("{call "
				+ SPS_GET_PARTICIPANT + " }");
		cni_sp_cs.setFetchDirection(ResultSet.FETCH_FORWARD);
		return cni_sp_cs.executeQuery();
		
	}
		

	/*----------------------------------------------------------------------*/
	/**
	 * Initialise the database connection to the database.
	 * 
	 * @throws Exception
	 */
	/*----------------------------------------------------------------------*/
	public void initialise() throws Exception
	{
		if (connection == null)
		{
			connection = JdbcManager.getDefaultConnection();
			connection.setAutoCommit(true);
			connection.setReadOnly(true);
		}
	}

	/*----------------------------------------------------------------------*/
	/**
	 * disconnect the database connection.
	 * 
	 * @throws Exception
	 */
	/*----------------------------------------------------------------------*/
	public void disconnect() throws Exception
	{
		try
		{
			if (!(connection == null))
			{
				JdbcManager.cleanup(connection);
			}
		} catch (SQLException e_sql)
		{
			throw new Exception(e_sql);
		} finally
		{
			connection = null;
		}
	}

	/*----------------------------------------------------------------------*/
	/**
	 * @return Initialise status.
	 */
	/*----------------------------------------------------------------------*/
	public boolean isInitialised()
	{
		return (connection != null);
	}

	/* ====================================================================== */
	// CONSTANTS
	/* ====================================================================== */
	private final String	SPS_GET_PARTICIPANT		= "sps_participantList_queryList_sp";

	/* ====================================================================== */
	// PRIVATE VARIABLES
	/* ====================================================================== */
	private Connection		connection			= null;
	

}
