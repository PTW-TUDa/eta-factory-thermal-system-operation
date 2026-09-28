within ETAFactoryThemalSupplySystems.Strategies.Interfaces;
model localSetParametersStrategy_FMUConnector
    extends ThermalSystemsControlLib.BaseClasses.Icons.Interface_Icon;


  localSetParametersStrategy localSetParametersStrategy1 annotation (Placement(transformation(extent={{100,-10},{120,10}})));
  Modelica.Blocks.Math.RealToBoolean R2B_bProductionModeActivated(threshold=0.1) annotation (Placement(transformation(extent={{-40,50},{-20,70}})));
  Modelica.Blocks.Math.RealToBoolean R2B_bHeatingModeActivated(threshold=0.1) annotation (Placement(transformation(extent={{-40,-70},{-20,-50}})));
  Modelica.Blocks.Interfaces.RealInput bProductionModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-140,40},{-100,80}})));
  Modelica.Blocks.Interfaces.RealInput bHeatingModeActivated "Connector of Real input signal" annotation (Placement(transformation(extent={{-140,-80},{-100,-40}})));
equation
  //convert real to boolean because eta utility can only handle reals
  localSetParametersStrategy1.bProductionModeActivated = R2B_bProductionModeActivated.y;
  localSetParametersStrategy1.bHeatingModeActivated = R2B_bHeatingModeActivated.y;

  connect(R2B_bProductionModeActivated.u, bProductionModeActivated) annotation (Line(points={{-42,60},{-120,60}}, color={0,0,127}));
  connect(R2B_bHeatingModeActivated.u, bHeatingModeActivated) annotation (Line(points={{-42,-60},{-120,-60}}, color={0,0,127}));
  annotation (Icon(coordinateSystem(preserveAspectRatio=false)), Diagram(coordinateSystem(preserveAspectRatio=false)));
end localSetParametersStrategy_FMUConnector;
