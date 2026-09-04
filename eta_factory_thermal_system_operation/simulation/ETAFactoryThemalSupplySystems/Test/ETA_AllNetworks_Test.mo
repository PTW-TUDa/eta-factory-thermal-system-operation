within ETAFactoryThemalSupplySystems.Test;
model ETA_AllNetworks_Test
  extends ThermalSystemsControlLib.BaseClasses.Icons.Test_Icon;
  ETA_AllNetworks_Core eTA_AllNetworks_Core(redeclare package Medium = ThermalSystemsControlLib.BaseClasses.Media.Water) annotation (Placement(transformation(extent={{-26,60},{40,80}})));
  Modelica.Blocks.Sources.Sine ambient_temperature(
    amplitude=15,
    f=1/(24*60*60),
    offset=10) annotation (Placement(transformation(extent={{-196,-56},{-176,-36}})));
  Modelica.Blocks.Sources.Pulse QFlow_Underfloor_HNLT_CN(
    amplitude=-40,
    width=20,
    period(displayUnit="h") = 43200,
    startTime(displayUnit="h") = 900) annotation (Placement(transformation(extent={{-168,-74},{-148,-54}})));
  Modelica.Blocks.Sources.Pulse VFlow_Underfloor_HNLT_CN(
    amplitude=1.4,
    width=20,
    period(displayUnit="h") = 43200,
    startTime(displayUnit="h") = 900) annotation (Placement(transformation(extent={{-142,-94},{-122,-74}})));
  Modelica.Blocks.Sources.Pulse QFlow_CMH_HNHT(
    amplitude=-35,
    width=10,
    period(displayUnit="h") = 21600,
    startTime(displayUnit="h")) annotation (Placement(transformation(extent={{-82,20},{-62,40}})));
  Modelica.Blocks.Sources.Pulse VFlow_CMH_HNHT(
    amplitude=2,
    width=10,
    period(displayUnit="h") = 21600) annotation (Placement(transformation(extent={{-112,4},{-92,24}})));
  Modelica.Blocks.Sources.Pulse QFlow_CMS_HNLT(amplitude=5, period(displayUnit="h") = 1440) annotation (Placement(transformation(extent={{-140,-14},{-120,6}})));
  Modelica.Blocks.Sources.Pulse VFlow_CMS_HNLT(
    amplitude=0.5,
    period(displayUnit="h") = 1440,
    offset=0) annotation (Placement(transformation(extent={{-170,-32},{-150,-12}})));
  Modelica.Blocks.Sources.RealExpression bProductionMode(y=0) annotation (Placement(transformation(extent={{-140,70},{-120,90}})));
  Modelica.Blocks.Sources.RealExpression bHeatingMode(y=1) annotation (Placement(transformation(extent={{-168,60},{-148,80}})));
  Modelica.Blocks.Sources.ContinuousClock continuousClock annotation (Placement(transformation(extent={{-100,80},{-80,100}})));
  Modelica.Blocks.Math.Gain convert_s_to_hour(k=1/(60*60)) annotation (Placement(transformation(extent={{-66,80},{-46,100}})));
  Modelica.Blocks.Sources.RealExpression bProductionMode1(y=0)
                                                              annotation (Placement(transformation(extent={{-54,34},{-34,54}})));
  Modelica.Blocks.Sources.Pulse QFlow_CMC_CN(
    amplitude=10,
    width=40,
    period(displayUnit="h") = 43200,
    startTime(displayUnit="h") = 900) annotation (Placement(transformation(extent={{-112,-116},{-92,-96}})));
  Modelica.Blocks.Sources.Pulse VFlow_CMC_CN(
    amplitude=1.4,
    width=40,
    period(displayUnit="h") = 43200,
    startTime(displayUnit="h") = 900) annotation (Placement(transformation(extent={{-86,-136},{-66,-116}})));
equation
  connect(eTA_AllNetworks_Core.bProductionModeActivated, bProductionMode.y) annotation (Line(points={{-28,74},{-114,74},{-114,80},{-119,80}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.bHeatingModeActivated, bHeatingMode.y) annotation (Line(points={{-28,70},{-147,70}}, color={0,0,127}));
  connect(continuousClock.y, convert_s_to_hour.u) annotation (Line(points={{-79,90},{-68,90}}, color={0,0,127}));
  connect(convert_s_to_hour.y, eTA_AllNetworks_Core.hour) annotation (Line(points={{-45,90},{-36,90},{-36,80},{-28,80}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fHeatFlowRate_StaticHeating, bProductionMode1.y) annotation (Line(points={{-26,58},{-26,44},{-33,44}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fVolumeFlowRate_StaticHeating, bProductionMode1.y) annotation (Line(points={{-22,58},{-22,44},{-33,44}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.T_ambient, ambient_temperature.y) annotation (Line(points={{16,58},{16,-46},{-175,-46}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fHeatFlowRate_CentralMachineHeatingHNHT, QFlow_CMH_HNHT.y) annotation (Line(points={{-18,58},{-18,30},{-61,30}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fVolumeFlowRate_CentralMachineHeatingHNHT, VFlow_CMH_HNHT.y) annotation (Line(points={{-14,58},{-14,14},{-91,14}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fHeatFlowRate_CentralMachineSupplyHNLT, QFlow_CMS_HNLT.y) annotation (Line(points={{-10,58},{-10,-4},{-119,-4}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fVolumeFlow_CentralMachineSupplyHNLT, VFlow_CMS_HNLT.y) annotation (Line(points={{-6,58},{-6,-22},{-149,-22}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fHeatFlowRate_Compressor, bProductionMode1.y) annotation (Line(points={{-2,58},{-2,44},{-33,44}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fVolumeFlowRate_Compressor, bProductionMode1.y) annotation (Line(points={{2,58},{2,44},{-33,44}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fHeatFlowRate_OuterCapillaryTubeMats, bProductionMode1.y) annotation (Line(points={{6,58},{6,44},{-33,44}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fVolumeFlow_OuterCapillaryTubeMats, bProductionMode1.y) annotation (Line(points={{10,58},{10,44},{-33,44}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fHeatFlowRate_UnderfloorHeating, QFlow_Underfloor_HNLT_CN.y) annotation (Line(points={{20,58},{20,-64},{-147,-64}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fVolumeFlowRate_UnderfloorHeating, VFlow_Underfloor_HNLT_CN.y) annotation (Line(points={{24,58},{24,-84},{-121,-84}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fHeatFlowRate_InnerCapillaryTubeMats, bProductionMode1.y) annotation (Line(points={{28,58},{28,44},{-33,44}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fVolumeFlowRate_InnerCapillaryTubeMats, bProductionMode1.y) annotation (Line(points={{32,58},{32,44},{-33,44}}, color={0,0,127}));
  connect(eTA_AllNetworks_Core.fHeatFlowRate_CentralMachineCoolingCN, QFlow_CMC_CN.y) annotation (Line(points={{36,58},{36,-104},{-91,-104},{-91,-106}}, color={0,0,127}));
  connect(VFlow_CMC_CN.y, eTA_AllNetworks_Core.fVolumeFlowRate_CentralMachineCoolingCN) annotation (Line(points={{-65,-126},{40,-126},{40,58}}, color={0,0,127}));
  annotation (
    Diagram(coordinateSystem(extent={{-240,-260},{80,100}})),
    Icon(coordinateSystem(extent={{-240,-260},{80,100}})),
    experiment(
      StopTime=1,
      Tolerance=0.001,
      __Dymola_Algorithm="Cerk45"));
end ETA_AllNetworks_Test;
