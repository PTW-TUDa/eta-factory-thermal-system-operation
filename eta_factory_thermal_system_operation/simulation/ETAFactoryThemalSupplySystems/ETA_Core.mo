within ETAFactoryThemalSupplySystems;
model ETA_Core
  extends ThermalSystemsControlLib.BaseClasses.Icons.Applications_Icon;
  ETAFactoryThemalSupplySystems.ThermalNetworks.HNHT HNHT(
    T_start=T_start_HNHT,
    BufferStorage_T_start_lower=BufferHNHT_T_start_lower,
    BufferStorage_T_start_mid=BufferHNHT_T_start_mid,
    BufferStorage_T_start_upper=BufferHNHT_T_start_upper,
    VSIStorageSystem_T_start_lower=ActiveStorageHNHT_T_start_lower,
    VSIStorageSystem_T_start_mid=ActiveStorageHNHT_T_start_mid,
    VSIStorageSystem_T_start_upper=ActiveStorageHNHT_T_start_upper,
    redeclare package Medium = Medium)                                                                  annotation (Placement(transformation(extent={{-90,0},{-70,20}})));

  ETAFactoryThemalSupplySystems.ThermalNetworks.HNHT_HNLT HNHT_HNLT(redeclare package Medium = Medium)
                                                                    annotation (Placement(transformation(extent={{-50,0},{-30,20}})));
  ETAFactoryThemalSupplySystems.ThermalNetworks.HNLT HNLT(
    T_start=T_start_HNLT,
    T_start_lower_HNLT=BufferHNLT_T_start_lower,
    T_start_mid_HNLT=BufferHNLT_T_start_mid,
    T_start_upper_HNLT=BufferHNLT_T_start_upper,
    T_start_ActiveStorage_lower_HNLT=ActiveStorageHNLT_T_start_lower,
    T_start_ActiveStorage_mid_HNLT=ActiveStorageHNLT_T_start_mid,
    T_start_ActiveStorage_upper_HNLT=ActiveStorageHNLT_T_start_upper,
    redeclare package Medium = Medium)                                                                  annotation (Placement(transformation(extent={{-10,0},{10,20}})));
  ETAFactoryThemalSupplySystems.Strategies.Strategy.StrategyController Strategy annotation (Placement(transformation(extent={{-10,60},{10,80}})));
  ETAFactoryThemalSupplySystems.ThermalNetworks.Ambient Ambient annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={0,-50})));
  ETAFactoryThemalSupplySystems.ThermalNetworks.HNLT_CN HNLT_CN(redeclare package Medium = Medium,
    port_a_CN_producer_return(redeclare package Medium = Medium),
    port_a_HNLT_producer_return(redeclare package Medium = Medium),
    port_a_HNLT_consumer_feed(redeclare package Medium = Medium),
    port_b_HNLT_producer_feed(redeclare package Medium = Medium),
    T_start_HNLT=T_start_HNLT,
    T_start_CN=T_start_CN)                                      annotation (Placement(transformation(extent={{30,0},{50,20}})));
  ETAFactoryThemalSupplySystems.ThermalNetworks.CN CN(
    T_start=T_start_CN,
    T_start_lower_CN=BufferCN_T_start_lower,
    T_start_mid_CN=BufferCN_T_start_mid,
    T_start_upper_CN=BufferCN_T_start_upper,
    T_start_ActiveStorage_lower_CN=ActiveStorageCN_T_start_lower,
    T_start_ActiveStorage_upper_CN=ActiveStorageCN_T_start_upper,
    redeclare package Medium = Medium,
    T_start_ActiveStorage_mid_CN=ActiveStorageCN_T_start_mid)                                       annotation (Placement(transformation(extent={{70,0},{90,20}})));
  Modelica.Blocks.Interfaces.RealInput T_ambient "Connector of Real input signal 1" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={0,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_StaticHeating "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-420,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_CentralMachineHeatingHNHT "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-340,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_Compressor "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-180,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_UnderfloorHeating annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={40,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_InnerCapillaryTubeMats annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={120,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_CentralMachineCoolingCN "Connector of Real input signal" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={200,-120})));
  parameter Modelica.Units.SI.Temperature T_start_HNHT=338.15 "Start value of boundaries and volumes HNHT";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNHT_T_start_lower=328.15 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNHT_T_start_mid=333.15 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNHT_T_start_upper=338.15 "Start value of temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNHT_T_start_lower=333.15 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNHT_T_start_mid=338.15 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNHT_T_start_upper=343.15 "Start value for upper temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNLT_T_start_lower=318.15 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNLT_T_start_mid=323.15 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferHNLT_T_start_upper=323.15 "Start value of temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNLT_T_start_lower=318.15 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNLT_T_start_mid=320.65 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageHNLT_T_start_upper=323.15 "Start value for upper temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferCN_T_start_lower=288.15 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferCN_T_start_mid=290.65 "Start value of temperature";
  parameter Modelica.Media.Interfaces.Types.Temperature BufferCN_T_start_upper=293.15 "Start value of temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageCN_T_start_lower=288.15 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageCN_T_start_mid=293.15 "Start value for lower temperature";
  parameter Modelica.Units.SI.Temperature ActiveStorageCN_T_start_upper=298.15 "Start value for upper temperature";
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_StaticHeating "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-380,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_CentralMachineHeatingHNHT "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-300,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_UnderfloorHeating "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={80,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_CentralMachineCoolingCN "Prescribed mass flow rate" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={240,-120})));
  Modelica.Blocks.Interfaces.RealInput bProductionModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-460,20},{-420,60}})));
  Modelica.Blocks.Interfaces.RealInput bHeatingModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-460,-20},{-420,20}})));
  replaceable package Medium = Modelica.Media.Water.ConstantPropertyLiquidWater annotation (choicesAllMatching=true);
  Modelica.Blocks.Interfaces.RealInput hour "Connector of Real input signal used as measurement signal" annotation (Placement(transformation(extent={{-460,80},{-420,120}})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_Compressor "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-140,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlowRate_InnerCapillaryTubeMats annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={160,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_OuterCapillaryTubeMats "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-60,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_OuterCapillaryTubeMats "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-100,-120})));
  Modelica.Blocks.Interfaces.RealInput fVolumeFlow_CentralMachineSupplyHNLT "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-220,-120})));
  Modelica.Blocks.Interfaces.RealInput fHeatFlowRate_CentralMachineSupplyHNLT "Input signal connector" annotation (Placement(transformation(
        extent={{-20,-20},{20,20}},
        rotation=90,
        origin={-260,-120})));
  parameter Modelica.Units.SI.Temperature T_start_HNLT=313.15  "Start temperature of volumes";
  parameter Modelica.Units.SI.Temperature T_start_CN=288.15  "Start temperature of volumes";
  inner Modelica.Fluid.System system(
    allowFlowReversal=true,
    energyDynamics=Modelica.Fluid.Types.Dynamics.FixedInitial,
    T_start=T_start)                                   annotation (Placement(transformation(extent={{220,78},{240,98}})));
equation
  connect(Ambient.ambientState, HNHT.ambientState) annotation (Line(points={{0,-39},{0,-20},{-80,-20},{-80,-1}},                       color={0,0,0}));
  connect(Strategy.ambientState, HNHT.ambientState) annotation (Line(points={{0,81},{0,84},{-110,84},{-110,-20},{-80,-20},{-80,-1}}));
  connect(HNLT.ambientState, HNHT.ambientState) annotation (Line(points={{0,-1},{0,-20},{-80,-20},{-80,-1}}));
  connect(CN.ambientState, HNHT.ambientState) annotation (Line(points={{80,-1},{80,-20},{-80,-20},{-80,-1}}));
  connect(HNHT.controlAutomatic, Strategy.hnhtControl) annotation (Line(points={{-85,21},{-85,59},{-14,59}},color={0,0,0}));
  connect(HNHT.localState1, Strategy.hnhtState) annotation (Line(points={{-75,21},{-75,50},{-10,50},{-10,59}},
                                                                                                           color={0,0,0}));
  connect(HNHT_HNLT.controlAutomatic, Strategy.hnhtHnltLinkageControl) annotation (Line(points={{-40,21},{-40,40},{-6,40},{-6,59}},
                                                                                                                                  color={0,0,0}));
  connect(Strategy.hnltControl, HNLT.controlAutomatic) annotation (Line(points={{2,59},{2,21},{5,21}},    color={0,0,0}));
  connect(Strategy.hnltState, HNLT.localState1) annotation (Line(points={{-2,59},{-2,21},{-5,21}},
                                                                                                color={0,0,0}));
  connect(Strategy.hnltCnLinkageControl,HNLT_CN. controlAutomatic) annotation (Line(points={{6,59},{6,40},{40,40},{40,21}},   color={0,0,0}));
  connect(Strategy.cnState,CN. localState1) annotation (Line(points={{10,59},{10,50},{75,50},{75,21}}, color={0,0,0}));
  connect(Strategy.cnControl,CN. controlAutomatic) annotation (Line(points={{14,59},{86,59},{86,21},{85,21}}, color={0,0,0}));
  connect(HNLT_CN.ambientState, HNHT.ambientState) annotation (Line(points={{40,-1},{40,-20},{-80,-20},{-80,-1}}));
  connect(Strategy.bProductionModeActivated, bProductionModeActivated) annotation (Line(points={{-12,72},{-400,72},{-400,40},{-440,40}},
                                                                                                                    color={0,0,127}));
  connect(Strategy.bHeatingModeActivated, bHeatingModeActivated) annotation (Line(points={{-12,68},{-380,68},{-380,0},{-440,0}},color={0,0,127}));
  connect(HNHT.port_consumer_feed, HNHT_HNLT.port_a_HNHT_consumer_feed) annotation (Line(points={{-62,16},{-50,16}}, color={0,127,255}));
  connect(HNHT.port_consumer_return, HNHT_HNLT.port_b_HNHT_consumer_return) annotation (Line(points={{-61.8,4},{-50,4}}, color={0,127,255}));
  connect(HNHT.port_producer_return, HNHT_HNLT.port_HNHT_producer_return) annotation (Line(points={{-62,0},{-50,0}}, color={0,127,255}));
  connect(HNHT.port_producer_feed, HNHT_HNLT.port_HNHT_producer_feed) annotation (Line(points={{-62,20},{-50,20}}, color={0,127,255}));
  connect(Ambient.T_ambient, T_ambient) annotation (Line(points={{0,-62},{0,-120}}, color={0,0,127}));
  connect(Strategy.hour, hour) annotation (Line(points={{-11.8,78},{-300,78},{-300,100},{-440,100}}, color={0,0,127}));
  connect(CN.fHeatFlowRate_CentralMachineCooling, fHeatFlowRate_CentralMachineCoolingCN) annotation (Line(points={{87.2,-2},{132,-2},{132,-42},{200,-42},{200,-120}}, color={0,0,127}));
  connect(CN.fVolumeFlowRate_CentralMachineCooling, fVolumeFlowRate_CentralMachineCoolingCN) annotation (Line(points={{84,-2},{84,-20},{240,-20},{240,-120}}, color={0,0,127}));
  connect(HNLT_CN.fVolumeFlowRate_InnerCapillaryTubeMats, fVolumeFlowRate_InnerCapillaryTubeMats) annotation (Line(points={{48.6,-2},{48.6,-60},{160,-60},{160,-120}}, color={0,0,127}));
  connect(HNLT_CN.fHeatFlowRate_InnerCapillaryTubeMats, fHeatFlowRate_InnerCapillaryTubeMats) annotation (Line(points={{45,-2},{44,-2},{44,-64},{120,-64},{120,-120}}, color={0,0,127}));
  connect(HNLT_CN.fVolumeFlowRate_UnderfloorHeating, fVolumeFlowRate_UnderfloorHeating) annotation (Line(points={{37.6,-2},{37.6,-70},{80,-70},{80,-120}}, color={0,0,127}));
  connect(fHeatFlowRate_UnderfloorHeating, HNLT_CN.fHeatFlowRate_UnderfloorHeating) annotation (Line(points={{40,-120},{40,-80},{34,-80},{34,-2}}, color={0,0,127}));
  connect(HNLT.fVolumeFlow_OuterCapillaryTubeMats, fVolumeFlow_OuterCapillaryTubeMats) annotation (Line(points={{15.4,-2},{15.4,-84},{-60,-84},{-60,-120}}, color={0,0,127}));
  connect(HNLT.fHeatFlowRate_OuterCapillaryTubeMats, fHeatFlowRate_OuterCapillaryTubeMats) annotation (Line(points={{12,-2},{12,-80},{-100,-80},{-100,-120}}, color={0,0,127}));
  connect(HNLT.fVolumeFlow_Compressor, fVolumeFlowRate_Compressor) annotation (Line(points={{-3,-2},{-4,-2},{-4,-72},{-140,-72},{-140,-120}}, color={0,0,127}));
  connect(HNLT.fHeatFlowRate_Compressor, fHeatFlowRate_Compressor) annotation (Line(points={{-7,-2},{-7,-68},{-180,-68},{-180,-120}}, color={0,0,127}));
  connect(HNLT.fVolumeFlow_CentralMachineSupply, fVolumeFlow_CentralMachineSupplyHNLT) annotation (Line(points={{-12,-2},{-12,-34},{-220,-34},{-220,-120}}, color={0,0,127}));
  connect(HNLT.fHeatFlowRate_CentralMachineSupply, fHeatFlowRate_CentralMachineSupplyHNLT) annotation (Line(points={{-15.4,-2},{-24,-2},{-24,-32},{-260,-32},{-260,-120}}, color={0,0,127}));
  connect(HNHT.fHeatFlowRate_StaticHeating, fHeatFlowRate_StaticHeating) annotation (Line(points={{-88,-2},{-94,-2},{-94,0},{-420,0},{-420,-120}}, color={0,0,127}));
  connect(fVolumeFlowRate_StaticHeating, HNHT.fVolumeFlow_StaticHeating) annotation (Line(points={{-380,-120},{-380,-8},{-84,-8},{-84,-2}}, color={0,0,127}));
  connect(HNHT.fHeatFlowRate_CentralMachineHeating, fHeatFlowRate_CentralMachineHeatingHNHT) annotation (Line(points={{-70.4,-2},{-70,-2},{-70,-14},{-340,-14},{-340,-120}}, color={0,0,127}));
  connect(HNHT.fVolumeFlow_CentralMachineHeating, fVolumeFlowRate_CentralMachineHeatingHNHT) annotation (Line(points={{-64.8,-2},{-66,-2},{-66,-20},{-300,-20},{-300,-120}}, color={0,0,127}));
  connect(HNLT_CN.bHeatingMode, bHeatingModeActivated) annotation (Line(points={{28,10},{20,10},{20,42},{-320,42},{-320,0},{-440,0}}, color={0,0,127}));
  connect(CN.port_a_HNLT_CN_consumer_return, HNLT_CN.port_b_CN_consumer_return) annotation (Line(points={{70,20},{50,20}}, color={0,127,255}));
  connect(HNLT_CN.port_a_CN_producer_return, CN.port_b_HNLT_HNLT_CN_producer_return) annotation (Line(points={{50,16},{70,16}}, color={0,127,255}));
  connect(CN.port_a_HNLT_CN_producer_feed, HNLT_CN.port_b_CN_producer_feed) annotation (Line(points={{70,4},{50,4}}, color={0,127,255}));
  connect(HNLT_CN.port_a_CN_consumer_feed, CN.port_b_HNLT_CN_consumer_feed) annotation (Line(points={{50,0},{60,0},{60,0.2},{70,0.2}}, color={0,127,255}));
  connect(HNLT_CN.port_a_HNLT_producer_return, HNLT.port_b_HNLT_CN_producer_return) annotation (Line(points={{30,0},{10,0}}, color={0,127,255}));
  connect(HNLT_CN.port_b_HNLT_consumer_return, HNLT.port_a_HNLT_CN_consumer_return) annotation (Line(points={{30,4},{10,4}}, color={0,127,255}));
  connect(HNLT.port_b_HNLT_CN_consumer_feed, HNLT_CN.port_a_HNLT_consumer_feed) annotation (Line(points={{10,16},{30,16}}, color={0,127,255}));
  connect(HNLT.port_a_HNLT_CN_producer_feed, HNLT_CN.port_b_HNLT_producer_feed) annotation (Line(points={{10,20},{30,20}}, color={0,127,255}));
  connect(HNLT.port_a_HNHT_HNLT_producer_feed, HNHT_HNLT.port_b_HNLT_producer_feed) annotation (Line(points={{-10,20},{-30,20}}, color={0,127,255}));
  connect(HNLT.port_b_HNHT_HNLT_consumer_feed, HNHT_HNLT.port_a_HNLT_consumer_feed) annotation (Line(points={{-10,16},{-30,16}}, color={0,127,255}));
  connect(HNHT_HNLT.port_b_HNLT_consumer_return, HNLT.port_a_HNHT_HNLT_consumer_return) annotation (Line(points={{-30,4},{-10,4}}, color={0,127,255}));
  connect(HNHT_HNLT.port_a_HNLT_producer_return, HNLT.port_b_HNHT_HNLT_producer_return) annotation (Line(points={{-30,0},{-10,0}}, color={0,127,255}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false,
        extent={{-420,-100},{240,100}},
        grid={2,2})),                                            Diagram(coordinateSystem(preserveAspectRatio=false,
        extent={{-420,-100},{240,100}},
        grid={2,2})),
    experiment(
      StopTime=86400,
      Interval=30,
      __Dymola_fixedstepsize=0.001,
      __Dymola_Algorithm="Cvode"),
    __Dymola_experimentFlags(Advanced(
        InlineMethod=0,
        InlineOrder=2,
        InlineFixedStep=0.001)),
    Documentation(info="<html>
<p>This model implements the coupled thermal network use case of the ETA Research Factory, covering all three thermal networks: HNHT, HNLT, and CN as well as linkage networks HNHT_HNLT and HNLT_CN. Not all systems of each network are represented &mdash; the following are excluded: OvenExhaust (HNHT), OvenSealing (HNLT), and HeatPumpAir (HNLT_CN).</p>
<p><br>The producer, storage, and network-coupling systems are modeled in detail and are controllable model inputs: CHP1 (HNHT), CHP2 (HNHT), Condensing Boiler (HNHT), VSI (HNHT); HP1 (HNHT_HNLT), HEX1 (HNHT_HNLT); HVFA (HNLT); HP2 (HNLT_CN); Chiller, HVFA (CN).</p>
<p><br>The remaining consumer systems are simplified as ideal consumers, with mass flow and heat flow provided as external load signal inputs: StaticHeating, CentralMachineHeating (HNHT); OuterCapillaryTubeMats (HNLT), CentralMachineSupply (HNLT), Compressor (HNLT); UnderfloorHeating (HNLT_CN), InnerCapillaryTubeMats (HNLT_CN); CentralMachineCooling (CN). </p>
<p><br><br><br>This model can be exported as an FMU and integrated in simulation environments.</p>
<p>Other model inputs are:</p>
<ul>
<li>bHeatingModeActivated (0/1) &mdash; determines the operating mode (heating/cooling) of the coupled HNLT_CN network</li>
<li>bProductionModeActivated (0/1)</li>
<li>T_ambient</li>
<li>hour</li>
</ul>
<p>Some model parameters are propagated. This includes the following categories:</p>
<ul>
<li>Temperatures: To be initialized at simulation start t=0</li>
<li>Parameter Identification: Parameters available for parameter identification (for now, only HNHT)</li>
<li>Constants: Parameters can not be changed after compiling and therefore not available for parameter identificatio</li>
</ul>
</html>"));
end ETA_Core;
